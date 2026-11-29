"""Deterministic physical-engineering deliverable verifier & MCP router for PLE.

Pure Python standard-library module designed to eliminate silent G = 0 hard-gate
failures on Physical-Engineering's Last Exam:
- Stage-0 immutable baseline snapshot so legacy reference files with #REF! never
  trigger false positives.
- Deterministic validation of created/modified deliverables (.zip, .xlsx/.xlsm,
  .py, .json, .csv, .ifc, .dxf, .md/.txt) inside the task container.
- Domain-priority MCP slot allocation so authoritative engineering servers
  (CAD/BIM, OpenProject, Wiki, SQL, Nextcloud, Email, Spreadsheets) remain
  directly callable ahead of redundant filesystem/shell wrappers.
"""

from __future__ import annotations

import base64
import json
import re
from typing import Any

# Pure stdlib snapshot script run once inside the task container before work starts.
_SNAPSHOT_PY = r"""
import json, os, sys
roots = []
for r in [os.getcwd(), "/app", "/filesystem"]:
    if os.path.isdir(r) and r not in roots:
        roots.append(r)
snap = {}
skip_dirs = {".git", "__pycache__", "node_modules", ".venv", "venv", ".cache"}
for root in roots:
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in skip_dirs]
        for fn in fns:
            p = os.path.join(dp, fn)
            try:
                st = os.stat(p)
                snap[p] = [st.st_size, st.st_mtime_ns]
            except OSError:
                pass
with open("/tmp/.ple_stage0_snapshot.json", "w") as f:
    json.dump(snap, f)
print(f"snapshot_ok:{len(snap)}")
""".strip()

# Pure stdlib deterministic hard-gate auditor run inside the task container.
_AUDIT_PY = r"""
import ast, csv, io, json, os, re, sys, zipfile
import xml.etree.ElementTree as ET

EXCEL_ERRS = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!")
PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX|PLACEHOLDER)\b")
SI_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:kPa|MPa|mm|kN|MW|m/s)\b")
IMP_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:psf|psi|ksi|kip|kips|ft|BTU|CFM|mph)\b")

snap_path = "/tmp/.ple_stage0_snapshot.json"
baseline = {}
if os.path.exists(snap_path):
    try:
        with open(snap_path) as f:
            baseline = json.load(f)
    except Exception:
        baseline = {}

roots = []
for r in [os.getcwd(), "/app", "/filesystem"]:
    if os.path.isdir(r) and r not in roots:
        roots.append(r)

skip_dirs = {".git", "__pycache__", "node_modules", ".venv", "venv", ".cache"}
changed = []
unchanged_targets = []
target_dirs = ("/output/", "/submission/")

for root in roots:
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in skip_dirs]
        for fn in fns:
            p = os.path.join(dp, fn)
            if p.startswith("/tmp/.ple_"):
                continue
            try:
                st = os.stat(p)
                cur = [st.st_size, st.st_mtime_ns]
            except OSError:
                continue
            is_target = any(tok in p.replace("\\", "/") for tok in target_dirs)
            if p not in baseline or baseline[p] != cur:
                if p not in changed:
                    changed.append(p)
            elif is_target:
                unchanged_targets.append(p)

hard_errors = []
warnings = []
if unchanged_targets and changed:
    for p in sorted(unchanged_targets)[:10]:
        hard_errors.append(
            f"{p}: target deliverable in /output/ or /submission/ is UNCHANGED from Stage-0 baseline; run your script to write the updated deliverable before finishing"
        )

def check_xlsx_bytes(label, raw):
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            bad = zf.testzip()
            if bad is not None:
                hard_errors.append(f"{label}: corrupted xlsx member {bad}")
                return
            for name in zf.namelist():
                if not (name.startswith("xl/worksheets/") and name.endswith(".xml")):
                    continue
                data = zf.read(name).decode("utf-8", errors="replace")
                for tok in EXCEL_ERRS:
                    if tok in data:
                        hard_errors.append(f"{label} ({name}): Excel formula error {tok}")
                        break
                try:
                    root = ET.fromstring(data)
                    for elem in root.iter():
                        if elem.tag.endswith("}c") or elem.tag == "c":
                            if elem.attrib.get("t") == "e":
                                ref = elem.attrib.get("r", "?")
                                hard_errors.append(f"{label} ({name} cell {ref}): Excel error cell t='e'")
                                break
                except ET.ParseError as exc:
                    hard_errors.append(f"{label} ({name}): malformed worksheet XML ({exc})")
    except zipfile.BadZipFile:
        hard_errors.append(f"{label}: invalid zip/xlsx archive")

def check_payload(label, ext, raw):
    if len(raw) == 0:
        hard_errors.append(f"{label}: empty (0-byte) file")
        return
    if ext in (".xlsx", ".xlsm"):
        check_xlsx_bytes(label, raw)
    elif ext == ".py":
        try:
            ast.parse(raw.decode("utf-8", errors="replace"), filename=label)
        except SyntaxError as exc:
            hard_errors.append(f"{label}: Python SyntaxError line {exc.lineno}: {exc.msg}")
    elif ext == ".json":
        try:
            json.loads(raw.decode("utf-8", errors="replace"))
        except Exception as exc:
            hard_errors.append(f"{label}: invalid JSON ({exc})")
    elif ext == ".ifc":
        txt = raw.decode("utf-8", errors="replace")
        if "ISO-10303-21;" not in txt or "END-ISO-10303-21;" not in txt:
            hard_errors.append(f"{label}: IFC missing ISO-10303-21 header/trailer")
        elif "::" not in label and os.path.exists(label):
            # Validate with ifcopenshell in a subprocess if available so C++ segfaults
            # (signal 11) or STEP schema errors are caught before submission.
            import subprocess as _sp
            _r = _sp.run(
                [sys.executable, "-c",
                 "import sys\ntry:\n import ifcopenshell\nexcept ImportError:\n sys.exit(0)\n"
                 "m = ifcopenshell.open(sys.argv[1])\nassert len(list(m)) > 0, 'empty IFC'\n",
                 label],
                capture_output=True, text=True, timeout=20,
            )
            if _r.returncode != 0:
                msg = (_r.stderr or _r.stdout or f"exit {_r.returncode}").strip()[:200]
                hard_errors.append(
                    f"{label}: ifcopenshell parse failed (rc={_r.returncode}: {msg}); generate IFC via ifcopenshell API instead of raw text"
                )
    elif ext == ".dxf":
        txt = raw.decode("utf-8", errors="replace")
        if "EOF" not in txt or "ENTITIES" not in txt:
            hard_errors.append(f"{label}: DXF missing ENTITIES or EOF")
    elif ext == ".csv":
        txt = raw.decode("utf-8", errors="replace")
        try:
            rows = list(csv.reader(io.StringIO(txt)))
            if len(rows) < 1:
                hard_errors.append(f"{label}: CSV has 0 rows")
        except Exception as exc:
            hard_errors.append(f"{label}: invalid CSV ({exc})")
        if PLACEHOLDER_RE.search(txt):
            hard_errors.append(f"{label}: contains unresolved placeholder (TODO/TBD/FIXME)")
    elif ext in (".md", ".txt"):
        txt = raw.decode("utf-8", errors="replace")
        if PLACEHOLDER_RE.search(txt):
            hard_errors.append(f"{label}: contains unresolved placeholder (TODO/TBD/FIXME)")
        si = SI_RE.findall(txt)
        imp = IMP_RE.findall(txt)
        if len(si) >= 2 and len(imp) >= 2:
            warnings.append(f"{label}: mixed SI ({si[:3]}) and Imperial ({imp[:3]}) units detected")

def audit_file(path):
    ext = os.path.splitext(path)[1].lower()
    try:
        size = os.path.getsize(path)
    except OSError:
        return
    if size == 0:
        hard_errors.append(f"{path}: empty (0-byte) deliverable file")
        return
    if size > 64 * 1024 * 1024:
        warnings.append(f"{path}: large file ({size // (1024*1024)} MiB), skipped deep parse")
        return
    if ext == ".zip":
        try:
            with zipfile.ZipFile(path) as zf:
                bad = zf.testzip()
                if bad is not None:
                    hard_errors.append(f"{path}: corrupt zip member {bad}")
                    return
                names = [n for n in zf.namelist() if not n.endswith("/")]
                if not names:
                    hard_errors.append(f"{path}: zip archive has 0 files")
                    return
                for name in names:
                    iext = os.path.splitext(name)[1].lower()
                    if iext in (".xlsx", ".xlsm", ".py", ".json", ".ifc", ".dxf", ".csv", ".md", ".txt"):
                        info = zf.getinfo(name)
                        if info.file_size <= 32 * 1024 * 1024:
                            check_payload(f"{path}::{name}", iext, zf.read(name))
        except zipfile.BadZipFile:
            hard_errors.append(f"{path}: corrupt or non-zip file")
        return
    if ext in (".xlsx", ".xlsm", ".py", ".json", ".ifc", ".dxf", ".csv", ".md", ".txt"):
        try:
            with open(path, "rb") as f:
                raw = f.read()
            check_payload(path, ext, raw)
        except OSError as exc:
            warnings.append(f"{path}: unreadable ({exc})")

for p in sorted(changed)[:200]:
    audit_file(p)

out = {
    "changed_count": len(changed),
    "changed_files": sorted(changed)[:40],
    "hard_errors": hard_errors[:30],
    "warnings": warnings[:20],
}
print(json.dumps(out))
""".strip()

PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX|PLACEHOLDER)\b")
SI_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:kPa|MPa|mm|kN|MW|m/s)\b")
IMP_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:psf|psi|ksi|kip|kips|ft|BTU|CFM|mph)\b")

# Priority order for engineering MCP servers when direct slot budget is tight.
HIGH_PRIORITY_SERVERS = (
    "freecad",
    "cad",
    "ifc",
    "bim",
    "openproject",
    "wiki",
    "mysql",
    "postgres",
    "sql",
    "nextcloud",
    "mail",
    "email",
    "sheet",
    "excel",
    "calc",
    "pdf",
    "doc",
)
LOW_PRIORITY_SERVERS = ("filesystem", "fs", "shell", "bash", "code_execution")


def snapshot_command() -> str:
  """Returns a safe one-line bash command that records the Stage-0 file baseline."""
  b64 = base64.b64encode(_SNAPSHOT_PY.encode("utf-8")).decode("ascii")
  return (
      f"python3 -c \"import base64; exec(base64.b64decode('{b64}').decode())\""
  )


def audit_command() -> str:
  """Returns a safe one-line bash command that runs the deterministic deliverable audit."""
  b64 = base64.b64encode(_AUDIT_PY.encode("utf-8")).decode("ascii")
  return (
      f"python3 -c \"import base64; exec(base64.b64decode('{b64}').decode())\""
  )


def parse_audit_output(raw: str) -> dict[str, Any]:
  """Parses the JSON output produced by `audit_command()`."""
  for line in reversed(raw.splitlines()):
    line = line.strip()
    if line.startswith("{") and line.endswith("}"):
      try:
        return json.loads(line)
      except json.JSONDecodeError:
        pass
  return {
      "changed_count": 0,
      "changed_files": [],
      "hard_errors": [],
      "warnings": [f"audit_parse_note: {raw[:200]}"],
  }


def audit_final_message(text: str) -> tuple[list[str], list[str]]:
  """Audits a candidate final message for hard placeholders and unit mixing."""
  hard: list[str] = []
  warn: list[str] = []
  if "<|tool_call>" in (text or "") or "<tool_call|>" in (text or ""):
    hard.append(
        "final_message: contains raw <|tool_call> markup; execute tools cleanly"
        " and provide a real summary"
    )
  if PLACEHOLDER_RE.search(text or ""):
    hard.append("final_message: contains unresolved placeholder (TODO/TBD/FIXME)")
  si = SI_RE.findall(text or "")
  imp = IMP_RE.findall(text or "")
  if len(si) >= 2 and len(imp) >= 2:
    warn.append(
        f"final_message: mixed SI ({si[:3]}) and Imperial ({imp[:3]}) units"
    )
  return hard, warn


def mcp_server_priority(server_name: str) -> int:
  """Higher score keeps authoritative engineering MCP servers in direct slots."""
  low = server_name.lower()
  if any(k in low for k in HIGH_PRIORITY_SERVERS):
    return 100
  if any(k in low for k in LOW_PRIORITY_SERVERS):
    return 10
  return 50


_GEMMA_CALL_RE = re.compile(
    r"<\|tool_call>call:([A-Za-z0-9_.-]+)\{(.*?)\}<tool_call\|>",
    re.S,
)
_GEMMA_KV_RE = re.compile(
    r"([A-Za-z0-9_]+)\s*:\s*(?:<\|\"\|>(.*?)<\|\"\|>|\"((?:\\.|[^\"\\])*)\"|(-?\d+(?:\.\d+)?|true|false))",
    re.S,
)


def extract_inline_tool_calls(text: str) -> list[tuple[str, dict[str, Any]]]:
  """Recovers Gemma-4 raw `<|tool_call>call:name{...}<tool_call|>` tags leaked as text."""
  if "<|tool_call>" not in (text or ""):
    return []
  recovered: list[tuple[str, dict[str, Any]]] = []
  for m in _GEMMA_CALL_RE.finditer(text):
    fn_name = m.group(1).strip()
    body = m.group(2).strip()
    args: dict[str, Any] = {}
    for km in _GEMMA_KV_RE.finditer(body):
      key = km.group(1)
      if km.group(2) is not None:
        args[key] = km.group(2)
      elif km.group(3) is not None:
        try:
          args[key] = json.loads(f'"{km.group(3)}"')
        except Exception:
          args[key] = km.group(3)
      elif km.group(4) is not None:
        raw_v = km.group(4)
        if raw_v == "true":
          args[key] = True
        elif raw_v == "false":
          args[key] = False
        elif "." in raw_v:
          args[key] = float(raw_v)
        else:
          args[key] = int(raw_v)
    if fn_name:
      recovered.append((fn_name, args))
  return recovered

