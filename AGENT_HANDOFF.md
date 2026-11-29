# Agent Handoff Prompt — Google PLE ($400,000 USD) 29-Task Dev Run

请在当前这台支持 Docker 的主机上，接手并完成 **Kaggle `Google: Agent Harness on Physical-Engineering's Last Exam`（PLE，$400,000 USD）** 的 29 道公开 Dev 集全量评测与提交前校验，全程遵循 `$0` API 费原则。

## 1. 仓库与资料
- 本仓库（官方提交 Harness `v1.3`）：`https://github.com/shawn1905/ple-apex-harness`
- 详细部署手册：[DEPLOY_AND_RUN.md](DEPLOY_AND_RUN.md)
- 配套脚本（私有库 `kaggle-ple-400k/`，含 `colab_model_proxy.py` 和 `run_all_dev.py`）：`https://github.com/shawn1905/makemoney`
- 官方评测框架：`https://github.com/google-research/ple`

## 2. 按顺序自动执行
1. **拉取环境**：确认 `docker info`、`git`、`uv` 正常（建议剩余磁盘 >= 25GB，Docker 内存 >= 16GB）。在 `~/ple-work/` 下克隆 `google-research/ple`（`--depth 1`）与本仓库 `shawn1905/ple-apex-harness`，在 `ple/` 下执行 `uv sync` 及 `uv tool install harbor==0.20.0 --with websockets`。
2. **启动 `$0` 模型推理后端（`gemma-4-26b`）**：
   - 如本机有 >=16GB 显存 GPU 或可连 Google Colab L4 24GB，按 `DEPLOY_AND_RUN.md` 方案 A 下载 `llama.cpp` CUDA `b12843` + `unsloth/gemma-4-26B-A4B-it-GGUF`（`gemma-4-26B-A4B-it-UD-IQ4_XS.gguf`，12.66 GiB）。
   - **关键避坑**：
     - `LD_LIBRARY_PATH` 必须同时包含 `llama` 目录及解压出的 `cudart-llama-b12843-bin-ubuntu-cuda-12.8-x64` 子目录，并用 `nvidia-smi` 确认显存占用约 `14.4 GiB`（绝不可回退 CPU）；
     - 必须加 `--jinja --reasoning-budget 1024 -ngl 99 -c 65536 -fa on -ctk q8_0 -ctv q8_0`，防止 Gemma-4 无上限思考耗尽 token 不调用工具；
     - 端口避开 `8080`（用 `18080`），通过流式代理（`0.0.0.0:4000`，将任意 `-judge` 模型名重写为 `gemma-4-26b`）对外提供 OpenAI 接口。
   - 若有 GCP Vertex AI 额度，也可用官方 `ple/kit/model_proxy/start.sh`。
3. **写入 `~/ple-work/ple/local.env`（`chmod 600`，绝不入库）**：
   - `MODEL_PROXY_URL=http://127.0.0.1:4000`
   - `MODEL_PROXY_KEY=ple-local-key-001`
   - `JUDGE_MODEL=gemma-4-26b`
   - `HF_TOKEN=<用户提供的 Hugging Face Read Token>`（已审批通过 `google/physical-engineerings-last-exam`）
4. **先体检再全量跑 29 题**：
   - 先跑 `uv run python -m kit check ../ple-apex-harness --env-file local.env`，确认 `submission.yaml / files / build / model / listen / smoke / mcp` 全部 `[PASS]`。
   - 逐题跑完 `eval/dev_set.yaml` 全部 29 题（`--trials 1` 断点续跑，每题结束后清理 `plebench-task-*` 与 `hb__*` 临时 Docker 镜像防爆盘），自动导出至 `../ple-apex-harness/artifacts/` 与 `manifest.json`。
   - 严禁硬编码题目答案或手动编辑 `artifacts/`（遵守 `docs/rules.md`）。
5. **最终校验与交付**：
   - 全部 29 题跑完后关闭 Colab（如使用），在 `ple-apex-harness` 中 `git add -A && git commit` 推送至 `main`（先确认不含任何 `.env` 或 Token）。
   - 执行 `uv run python -m kit check ../ple-apex-harness --env-file local.env`，确认输出 **`ready to submit`**。
   - 输出 29 题逐题得分表、平均分，并起草一份符合 Kaggle Stage 1 要求（<= 2,000 词，声明 `#761330` Stage 2 切换至 Google 官方赞助旗舰模型如 `google-cloud/gemini-4-hydrogen` / `google-cloud/claude-opus-5-5`）的 Writeup 草稿。
