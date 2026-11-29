# ple-apex-harness

Hard-Gate Deterministic Engineering Agent Harness for **Google: Agent Harness on Physical-Engineering's Last Exam (PLE)**.

## Architecture
- **Stage-0 Immutable Baseline Snapshot**: Records `(size, mtime_ns)` of container inputs before execution so legacy reference sheets never cause false-positive format failures.
- **Domain-Priority Hybrid MCP Slot Partitioning**: Prioritizes engineering MCP servers (`freecad`, `cad`, `ifc`, `openproject`, `wiki`, `sql`, `nextcloud`, `email`, `spreadsheet`, `pdf`) ahead of redundant filesystem/shell wrappers when direct tool budgets are constrained.
- **Deterministic Deliverable Auditor (`verifier.py`)**: Pure-stdlib validation across `.zip`, `.xlsx`/`.xlsm` (XML `<c t="e">` + `#REF!`/`#DIV/0!`/`#VALUE!`/`#NAME?`/`#N/A`/`#NUM!`), `.py` (`ast.parse`), `.json`, `.csv`, `.ifc`, `.dxf`, unresolved `TODO`/`TBD`/`FIXME` placeholders, and SI/Imperial unit mixing.
- **Pre-Finish Hard-Gate Intercept**: Automatically audits created/modified deliverables and draft final messages before exit, triggering up to 2 targeted repair passes on any hard failure.
- **Multi-Model Stage 2 Ready (`#761330`)**: Built on OpenAI Chat Completions with explicit Claude `ephemeral` cache breakpoints and Gemini `extra_content` thought-signature preservation for zero-`400` compatibility across all 11 Google-sponsored models.
