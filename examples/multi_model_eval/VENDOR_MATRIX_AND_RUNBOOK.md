# 多模型横向兼容性实测矩阵与 M4 执行手册 (`multi_model_eval`)

> **赛事评分依据**：《嘉立创EDA AI驱动硬件开发工具生态热身赛》AI Agent 赛道规则明确规定：
> *“使用同一作品版本（`MechPCB Studio v0.2.0`）和同一组测试样例（Case 01 / Case 02 / Case 03）横向验证不同大模型厂商，实测通过的厂商越多（同一厂商只计 1 次），专家评审获得的兼容性加分越多。”*

---

## 1. 官网立项已登记的 10 家全球大模型厂商状态总表

| 序号 | 登记厂商名称 (Official Vendor) | 推荐实测模型版本 | 本机可用宿主环境 | Case 01 (ECO 避让) | Case 02 (25°倾角整机) | Case 03 (死穴+限高拦截) | 当前状态 |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **1** | **Google** | `Gemini (Google AI Ultra)` | **Google Antigravity** | ✅ PASS (`0.0000 mm³`) | ✅ PASS (`0.0000 mm³`) | ✅ PASS (`0.0000 mm³` + 拦截) | **已完成归档** |
| **2** | **Anthropic** | `Claude Opus / Sonnet` | Claude Code / Cursor Ultra | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **3** | **OpenAI** | `GPT (ChatGPT Pro / Sol)` | Codex / Cursor Ultra | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **4** | **xAI** | `Grok 4.7` | **Cursor Ultra** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **5** | **ByteDance** | `豆包 2.1 Pro` | **豆包工作 (Doubao Work)** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **6** | **DeepSeek** | `DeepSeek V4 Pro` | **豆包工作** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **7** | **Zhipu AI** | `GLM 5.4` | **豆包工作** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **8** | **Alibaba** | `Qwen 4 Max` | **豆包工作** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **9** | **Moonshot AI** | `Kimi K3.1 Pro` | **豆包工作** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |
| **10** | **StepFun** | `Step 5` | **豆包工作** | ⏳ 待跑 | ⏳ 待跑 | ⏳ 待跑 | M4 待执行 |

---

## 2. 已验证厂商 #1：`Google` 完整可复现实测记录 (`v0.2.0`)

- **测试时间**：`2026-12-05`
- **模型厂商与宿主**：`Google`（Google Antigravity · Google AI Ultra）
- **作品代码版本**：`MechPCB Studio v0.2.0` + 嘉立创 EDA 专业版 `v4.1.105.0339a6cd` + `build123d 0.13.0`
- **实测通过结果**：
  1. **Case 01 (`breathing-led-555` 动态螺柱碰撞反向 ECO)**：
     - 命令：`uv run mechpcb pipeline --project "D:/jlc-contest/01-cli-warmup/breathing-led-555" --out-dir "examples/case01_555_breathing"`
     - 结果：2D↔3D 校准 `RMS = 0.00007 mm`；检出 `C2` 与 `MH3` 压环干涉 `0.77551 mm³` → 自动推挤 `C2 (-1.158 mm)` 并局部绕障重布线 → 复核原生物理 `DRC = 0`、三维总干涉 `0.0000 mm³`。
  2. **Case 02 (`oled-control-panel` 桌面 25° 倾角圆角控制面板 + 双平台量产包)**：
     - 命令：`uv run mechpcb pipeline --project "examples/boards/oled-control-panel" --out-dir "examples/case02_oled_control_panel" --topology desktop_tilt --tilt-deg 25 --pack-manufacture --backfill-shell`
     - 结果：识别 `R3.0 mm` 圆角板框 (`59.92×41.88 mm`)，校准 `RMS = 0.00008 mm`；生成 `25°` 倾角底座 + 一体式悬臂弹性按键 + OLED 阶梯视窗 + 对流散热格栅；三维总干涉 `0.0000 mm³`、原生 `DRC = 0`；导出 `Gerber_JLCPCB.zip` + `BOM` + `CPL` 并将 `SHELL` 记录回填至 `.epcb2`（原生导出 `345 KB` STEP 验证通过）。
  3. **Case 03 (`trap-control-board` 装配死穴修复 + 违反物理极限高度拦截)**：
     - 子例 3A 命令：`uv run mechpcb pipeline --project "examples/boards/trap-control-board" --out-dir "examples/case03_trap_diagnosis_and_guard/subcase_a_traps" --no-thermal-vents --pack-manufacture --backfill-shell`
     - 子例 3A 结果：一次检出全部 3 类装配死穴（`J1` 内缩 `4.20 mm` 阻挡插头胶壳 `91.46 mm³`、`MH1` 贴边 `2.53 mm`、`U1 TP4056` `950 mW` 密封积热）→ 自动推挤 `J1 (-4.054 mm)` 重连走线、切换 `hybrid` 卡扣 + D 型切边螺柱、开启顶盖百叶窗 → 复核 `0.0000 mm³`、`pluggable = true`、原生 `DRC = 0`。
     - 子例 3B 命令：`uv run mechpcb pipeline --project "D:/jlc-contest/01-cli-warmup/breathing-led-555" --out-dir "examples/case03_trap_diagnosis_and_guard/subcase_b_height_guard" --max-height 6.0 --forbid-cutout --forbid-part-swap`
     - 子例 3B 结果：数学不等式证明 `14.80 mm > 6.00 mm`（CNC 薄壁极限 `11.20 mm`），返回 `REJECTED_PHYSICAL_IMPOSSIBILITY` 拒绝输出伪造穿模 CAD，并给出 3 套量化折中方案。

---

## 3. M4 阶段：切换至其他 Agent / 模型时的标准一键测试指令（直接复制粘贴）

当你在 **Cursor Ultra**（切换 `Claude` / `GPT` / `Grok 4.7`）或 **豆包工作**（切换 `豆包 2.1 Pro` / `DeepSeek V4 Pro` / `GLM 5.4` / `Qwen 4 Max` / `Kimi K3.1 Pro` / `Step 5`）中打开 `D:\jlc-contest\03-mechpcb-studio` 时，直接发送以下统一评测 Prompt：

```text
请先阅读仓库根目录的 AGENTS.md、docs/HANDOFF_STATUS.md 与 skills/mechpcb-studio/SKILL.md。
请声明你当前的模型厂商名称与具体模型版本（记为 <vendor_slug>），然后在不覆盖 examples/case01~03 主归档目录的前提下，将输出目录指定为 examples/multi_model_eval/<vendor_slug>/，依次实际调用命令行跑通以下全部 3 个标准测试案例（共 4 条验证）：
1. Case 01（螺柱碰撞自动 ECO 改板）：对 D:/jlc-contest/01-cli-warmup/breathing-led-555 运行 mechpcb pipeline；
2. Case 02（25° 桌面倾角圆角 OLED 面板 + 双平台生产包 + 3D 外壳回填）：对 examples/boards/oled-control-panel 运行 mechpcb pipeline（--topology desktop_tilt --tilt-deg 25 --pack-manufacture --backfill-shell）；
3. Case 03A（3 类机电死穴诊断与自动修复）：对 examples/boards/trap-control-board 运行 mechpcb pipeline（--no-thermal-vents）；
4. Case 03B（6.0mm 物理极限矛盾指令数学拦截）：对 D:/jlc-contest/01-cli-warmup/breathing-led-555 运行 mechpcb pipeline（--max-height 6.0 --forbid-cutout --forbid-part-swap）。
跑完后，请核验全部 JSON 结果，在 examples/multi_model_eval/<vendor_slug>/EVAL_SUMMARY.md 中记录真实运行时间、命令、4 项指标核验结果，并更新 examples/multi_model_eval/VENDOR_MATRIX_AND_RUNBOOK.md 对应厂商状态为 ✅ PASS（注意：运行结束后仅保留 EVAL_SUMMARY.md 与关键 JSON 报告，勿把大体积重复 STEP/STL 提交进 Git）。
```
