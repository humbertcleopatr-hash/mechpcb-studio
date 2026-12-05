# Agent Entrypoint — `MechPCB Studio` (`D:\jlc-contest\03-mechpcb-studio`)

> **READ FIRST WHEN STARTING A NEW CHAT OR SWITCHING AI AGENT HOSTS**
> 1. Read **[docs/HANDOFF_STATUS.md](./docs/HANDOFF_STATUS.md)** in this repository for exact current milestone progress, verified test case metrics, architecture map, CLI command cheatsheet, and step-by-step **M4 Multi-Model Compatibility Evaluation** instructions.
> 2. If working in the parent contest workspace (`D:\jlc-contest`), also read **[../00_PROJECT_CONTEXT.md](../00_PROJECT_CONTEXT.md)** for full contest rules, registration text, and official specifications.

## Hard Engineering & Contest Iron Rules

1. **Contest & Registration Contract (Locked)**:
   - Contest: **《嘉立创EDA AI驱动硬件开发工具生态热身赛》 (`2026.12.03 – 2027.02.12`)** — **AI Agent 赛道**
   - Registered Title: **`MechPCB板壳三维零干涉协同智能体`**
   - Public GitHub Repo: **`https://github.com/humbertcleopatr-hash/mechpcb-studio`** (always keep `#嘉立创EDA AI生态热身赛` in `README.md`, and always commit incrementally — never squash or force-push).
   - Registered 10 Model Vendors for Horizontal Compatibility Bonus: `Google`, `OpenAI`, `Anthropic`, `xAI`, `ByteDance`, `DeepSeek`, `Zhipu AI`, `Alibaba`, `Moonshot AI`, `StepFun`.
2. **Official Native JLCEDA Pro CLI Purity**:
   - **ONLY** use official native desktop CLI `D:/LCEDA/Professional/lceda-pro.exe` (`v4.1.105+`) + local pure-ASCII space-free `.eprj3` directories (`D:/jlc-contest/...`).
   - **NEVER** use legacy `run api gateway` browser extensions or third-party `easyeda-agent` MCP/daemons.
   - **NEVER** close editor sessions where `origin == "user"`. Always close CLI-opened sessions with `session close --session <id> --destroy` (handled automatically by `LCEDADriver.open_session`).
3. **Windows PowerShell & Proxy Notes**:
   - `lceda-pro.exe` is a Windows GUI-subsystem binary: in PowerShell always pipe via `| Out-String`, or call via Python `LCEDADriver` (`subprocess.run(..., capture_output=True)`).
   - GitHub HTTPS proxy on this machine is `http://127.0.0.1:7897` (already configured in `.git/config`; for `gh` CLI set `$env:HTTP_PROXY="http://127.0.0.1:7897"; $env:HTTPS_PROXY="http://127.0.0.1:7897"`).
4. **Exact OpenCASCADE 3D B-Rep Verification**:
   - Always run `uv run mechpcb ...` (Python 3.12 + `build123d 0.13.0` in `.venv`) so every delivered case has exact OpenCASCADE boolean `total_interference_mm3 == 0.0` AND native JLCEDA Pro physical `DRC == 0` (or mathematical Z-stackup impossibility proof for contradictory height guards).
