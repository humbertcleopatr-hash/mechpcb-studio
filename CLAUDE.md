# CLAUDE.md — `MechPCB Studio` Cross-Agent Bootstrap

When opening `D:\jlc-contest\03-mechpcb-studio` (or `D:\jlc-contest`), read **[AGENTS.md](./AGENTS.md)** and **[docs/HANDOFF_STATUS.md](./docs/HANDOFF_STATUS.md)** first before executing any commands.

## Quick Orientation
- **Project**: `MechPCB Studio` (`v0.3.0`) — Closed-loop ECAD-MCAD 3D zero-interference co-design AI Agent bridging official JLCEDA Pro (`D:/LCEDA/Professional/lceda-pro.exe` `v4.1.126` + `.eprj3`) and OpenCASCADE (`build123d 0.13.0`).
- **Python Environment**: `uv run mechpcb --help` (uses local `.venv` Python 3.12.13).
- **Agent Skill**: [`skills/mechpcb-studio/SKILL.md`](./skills/mechpcb-studio/SKILL.md)
- **Current Next Milestone (`M4`)**: Follow the exact instructions in [`docs/HANDOFF_STATUS.md`](./docs/HANDOFF_STATUS.md) to run standardized 3-case multi-model evaluations across the registered model vendors (`OpenAI`, `Anthropic`, `xAI`, `ByteDance`, `DeepSeek`, `Zhipu AI`, `Alibaba`, `Moonshot AI`, `StepFun`) and record logs in `examples/multi_model_eval/`.
