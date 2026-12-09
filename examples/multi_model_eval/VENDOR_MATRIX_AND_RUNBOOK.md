# 多模型横向兼容性实测矩阵与 M4 执行手册 (`multi_model_eval`)

> **赛事评分依据**：《嘉立创EDA AI驱动硬件开发工具生态热身赛》AI Agent 赛道规则明确规定：
> *“使用同一作品版本（`MechPCB Studio v0.4.0`）和同一组测试样例（Case 01 / Case 02 / Case 03）横向验证不同大模型厂商，实测通过的厂商越多（同一厂商只计 1 次），专家评审获得的兼容性加分越多。”*

---

## 1. 官网立项已登记的 10 家全球大模型厂商状态总表

| 序号 | 登记厂商名称 (Official Vendor) | 推荐实测模型版本 | 本机可用宿主环境 | Case 01 (ECO 避让) | Case 02 (25°倾角整机) | Case 03 (死穴+限高拦截) | 当前状态 |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **1** | **Google** | `Gemini (Google AI Ultra)` | **Google Antigravity** | ✅ PASS (`0.0000 mm³`) | ✅ PASS (`0.0000 mm³`) | ✅ PASS (`0.0000 mm³` + 拦截) | **已完成 v0.4.0 ([归档](./google/EVAL_SUMMARY.md), 2026-12-09)** |
| **2** | **Anthropic** | `Claude Opus / Sonnet` | Claude Code / Cursor Ultra | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **3** | **OpenAI** | `gpt-6.2-astra` | **OpenAI Codex CLI (v0.167.0)** | ✅ PASS (`0.0000 mm³`) | ✅ PASS (`0.0000 mm³`) | ✅ PASS (`0.0000 mm³` + 拦截) | **已完成 ([归档](./openai/EVAL_SUMMARY.md), 2026-12-06)** |
| **4** | **xAI** | `Grok 4.7` | **Cursor Ultra** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **5** | **ByteDance** | `豆包 2.1 Pro` | **豆包工作 (Doubao Work)** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **6** | **DeepSeek** | `DeepSeek V4 Pro` | **豆包工作** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **7** | **Zhipu AI** | `GLM 5.4` | **豆包工作** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **8** | **Alibaba** | `Qwen 4 Max` | **豆包工作** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **9** | **Moonshot AI** | `Kimi K3.1 Pro` | **豆包工作** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **10** | **StepFun** | `Step 5` | **豆包工作** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |

---

## 2. 已归档厂商实测报告索引（含时间戳、命令与产物 SHA-256 摘要）

- **`Google`**（`Gemini (Google AI Ultra)` @ `Google Antigravity`, `v0.4.0`）：[`google/EVAL_SUMMARY.md`](./google/EVAL_SUMMARY.md) | [`google/eval_record.json`](./google/eval_record.json) —— **`4 / 4 PASS`**（总耗时 `255.94s`）
- **厂商 #2 `OpenAI`**（`gpt-6.2-astra` @ `OpenAI Codex CLI v0.167.0`）：[`openai/EVAL_SUMMARY.md`](./openai/EVAL_SUMMARY.md) | [`openai/eval_record.json`](./openai/eval_record.json) —— **`4 / 4 PASS`**（总耗时 `229.34s`）

---

## 3. M4 阶段：切换至其他 Agent / 模型时的标准一键评测指令（直接复制粘贴）

本仓库已内置标准多模型实测与归档流水线 `uv run mechpcb eval-vendor`：它会在独立临时沙盒目录中真实调用 `lceda-pro` CLI 与 OpenCASCADE 跑完 **全部 4 大官方验收场景（Case 01 / Case 02 / Case 03A / Case 03B）**，记录精确耗时与产物 SHA-256 摘要，自动清理重复大体积 `.step/.stl` 临时文件避免撑大 Git 仓库，生成 `examples/multi_model_eval/<vendor_slug>/EVAL_SUMMARY.md` + `eval_record.json`，并自动将上方矩阵表对应厂商状态更新为 `✅ PASS`！

当你在 **Cursor Ultra**（切换 `Claude Opus 5.5` / `GPT-6.2 Sol` / `Grok 4.7`）、**OpenAI Codex CLI** 或 **豆包工作**（切换 `豆包 2.1 Pro` / `DeepSeek V4 Pro` / `GLM 5.4` / `Qwen 4 Max` / `Kimi K3.1 Pro` / `Step 5`）中打开 `D:\jlc-contest\03-mechpcb-studio` 时，直接发送以下统一 Prompt：

```text
请先阅读仓库根目录的 AGENTS.md 与 skills/mechpcb-studio/SKILL.md。
请确认你当前的大模型厂商名称（如 Anthropic / OpenAI / xAI / ByteDance / DeepSeek / Zhipu AI / Alibaba / Moonshot AI / StepFun）、具体模型版本与当前宿主名称：
1. 先运行 `uv run mechpcb doctor` 核验嘉立创 lceda-pro CLI 桥接与 OpenCASCADE 状态；
2. 运行标准四场景全流程横向兼容性实测归档命令：
   uv run mechpcb eval-vendor --vendor "<厂商英文或中文名>" --model "<你的具体模型名与版本>" --host "<当前宿主名称>"
3. 运行完成后，读取生成的 examples/multi_model_eval/<vendor_slug>/EVAL_SUMMARY.md 与 eval_record.json，向我汇报全部 4 项验收场景的量化核验结果。
```
