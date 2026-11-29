# Google PLE ($400,000 USD) — 独立主机一键运行手册

> **重要提醒**：`google-research/ple` 的评测套件 `harbor` 会在 Docker 内自动拉起 `egress-gost` 断网侧车容器，因此**请勿在禁止代理/gost 的免费沙箱上运行**；请在支持 Docker 的个人 Mac（Apple Silicon / Intel 均可，Docker Desktop 分配 >= 6 CPU, 16GB RAM）或普通 Linux 服务器上运行。

---

## 一、仓库结构

- **官方提交仓库（纯净 Harness，直接用于最终提交）**：`https://github.com/shawn1905/ple-apex-harness`（`v1.3`：Stage-0 基线隔离 + 确定性 `.zip`/`.xlsx`/`.py`/`.json`/`.ifc` `ifcopenshell` 子进程防崩溃校验 + 退出前自动修复环 + 领域优先 MCP 槽位 + 全 11 款赞助模型兼容）
- **配套运行脚本（存放在私有总库 `shawn1905/makemoney/kaggle-ple-400k/`）**：
  - `colab_model_proxy.py`：本地流式 OpenAI 代理（`0.0.0.0:4000 -> 127.0.0.1:8080`），自动处理 `eval/run.py` 的 `-judge` 模型名重写
  - `run_all_dev.py`：支持断点续跑的 29 题串行批跑脚本（每题结束自动清理临时 Docker 镜像防止爆盘，29 题全部跑完自动 `colab stop` 省 CU）

---

## 二、在其他主机（Mac / Linux）一键部署步骤

### Step 1：安装基础工具 & 拉取仓库
需要已安装 `docker`（启动中）、`git`、`uv`（`curl -LsSf https://astral.sh/uv/install.sh | sh`）。

```bash
mkdir -p ~/ple-work && cd ~/ple-work
git clone --depth 1 https://github.com/google-research/ple.git
git clone https://github.com/shawn1905/ple-apex-harness.git
git clone https://github.com/shawn1905/makemoney.git   # 仅需里面的 colab_model_proxy.py 与 run_all_dev.py

cd ~/ple-work/ple
uv sync
uv tool install harbor==0.20.0 --with websockets
```

### Step 2：准备模型后端（二选一，推荐方案 A 零 API 费）

#### 方案 A（推荐 · 零 API 费）：Colab L4 GPU 托管 `gemma-4-26B-A4B-it`
1. 在任意一台登录好 Google Colab 的机器上申请 L4 24GB GPU 并启动 `llama-server`（约 `2.3 CU/hr`，实测 `55.8 tok/s`）：
   ```bash
   mkdir -p /content/llama && cd /content/llama
   curl -fsSL -o llama.tgz https://github.com/ggml-org/llama.cpp/releases/download/b12843/llama-b12843-bin-ubuntu-cuda-12.8-x64.tar.gz
   curl -fsSL -o cudart.tgz https://github.com/ggml-org/llama.cpp/releases/download/b12843/cudart-llama-b12843-bin-ubuntu-cuda-12.8-x64.tar.gz
   tar -xzf llama.tgz --strip-components=1 && tar -xzf cudart.tgz && rm -f llama.tgz cudart.tgz
   curl -fL -o /content/llama/model.gguf https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF/resolve/main/gemma-4-26B-A4B-it-UD-IQ4_XS.gguf

   export LD_LIBRARY_PATH=/content/llama:/content/llama/cudart-llama-b12843-bin-ubuntu-cuda-12.8-x64:${LD_LIBRARY_PATH:-}
   /content/llama/llama-server \
     -m /content/llama/model.gguf \
     --alias gemma-4-26b --host 127.0.0.1 --port 18080 \
     -ngl 99 -c 65536 -np 1 -fa on -ctk q8_0 -ctv q8_0 \
     --jinja --reasoning-budget 1024 \
     --reasoning-budget-message $'\nConclude reasoning and emit your tool call or deliverable now.\n'
   ```
   > **关键参数说明**：`--reasoning-budget 1024` 非常关键！否则 Gemma 4 26B 在复杂工程题上容易把 8,192 token 全耗在内部思考里而不发出工具调用。
2. 在运行 Docker 的主机上建立 SSH 隧道（把 Colab `18080` 映射到本地 `8080`）并启动流式代理（监听 `0.0.0.0:4000`）：
   ```bash
   # 终端 1：SSH 隧道（如用 colab-cli）
   ssh -N -L 127.0.0.1:8080:127.0.0.1:18080 \
     -o "ProxyCommand=colab ssh --proxy-mode -s ple-vllm" root@ple-vllm

   # 终端 2：本地 OpenAI 代理（把任意 -judge 模型名重写为 gemma-4-26b）
   MODEL_PROXY_KEY="ple-local-key-001" python3 ~/ple-work/makemoney/kaggle-ple-400k/colab_model_proxy.py
   ```

#### 方案 B：使用官方 Vertex AI GCP 代理（如你有 GCP 额度）
```bash
gcloud auth application-default login
export VERTEXAI_PROJECT=<your-gcp-project> MODEL_PROXY_KEY=$(openssl rand -hex 24)
cd ~/ple-work/ple && kit/model_proxy/start.sh &
```

### Step 3：配置 `local.env`（绝不提交进 Git）
在 `~/ple-work/ple/local.env` 中写入（`HF_TOKEN` 用已通过 `google/physical-engineerings-last-exam` 权限审批的 Hugging Face 只读 Token）：

```bash
MODEL_PROXY_URL=http://127.0.0.1:4000
MODEL_PROXY_KEY=ple-local-key-001
JUDGE_MODEL=gemma-4-26b
HF_TOKEN=<你的 Hugging Face Read Token>
```

### Step 4：先跑 1 分钟体检，再全自动跑完 29 道公开 Dev 题

```bash
cd ~/ple-work/ple

# 1) 验证 Docker 构建 + 模型连通性 + smoke + mcp 全部 [PASS]
uv run python -m kit check ../ple-apex-harness --env-file local.env

# 2) 断点续跑全部 29 道公开 Dev 题（每题自动导出到 ../ple-apex-harness/artifacts/ 并自动清镜像）
uv run python eval/run.py ../ple-apex-harness --env-file local.env --trials 1
# 或单题/分批跑（磁盘较小的主机推荐）：
# uv run python eval/run.py ../ple-apex-harness --env-file local.env --tasks data-hall-mep-routing --trials 1
```

### Step 5：打包校验并推送提交（截止日期：`2027-01-05 23:59 UTC`）

```bash
cd ~/ple-work/ple-apex-harness
git add -A
git commit -m "Add complete 29-task dev artifacts"
git push origin main

# 最终提交前校验，确认输出 `ready to submit`
cd ~/ple-work/ple
uv run python -m kit check ../ple-apex-harness --env-file local.env
```

> **Stage 2 提分策略（官方规则 `#761330`）**：
> 用 `google-cloud/gemma-4-26b` 生成全部 29 题合法 `artifacts/` 后，在 Kaggle Stage 1 Writeup（上限 2,000 词）中清晰记录 Dev 模型与评测环境，并可在 Stage 2 切换至 Google 官方免费赞助的旗舰模型（如 `google-cloud/gemini-4-hydrogen` / `google-cloud/claude-opus-5-5` / `google-cloud/gemini-4-argon`），本 Harness 已原生兼容全部 11 款赞助模型（含 Claude 显式 `ephemeral` 缓存断点与 Gemini `extra_content` 思维签名）。
