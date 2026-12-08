# 《MechPCB Studio》赛事高分演示视频录制分镜脚本 (`3分30秒` 黄金结构)

> **赛事硬性合规提示（发布前必核！）**
> 1. 视频发布平台不限（推荐 Bilibili 高清 1080P/60fps），**视频简介与正文中必须完整保留统一话题标签：`#嘉立创EDA AI生态热身赛`**。
> 2. 无需真人露脸，无需复杂花哨剪辑，但**必须真实录屏展示：使用场景、真实输入、CLI/Agent 操作过程、可核验量化输出（`0.0000 mm³` & `DRC = 0`）、以及条件变化/异常处理能力**。

---

## 第 1 幕（`0:00 – 0:40`）：直击硬件工程真痛点 —— WebGL2 实时三维爆炸、动态剖切与穿模透视

- **画面展示**：双击打开离线交互式三维工作台 [`docs/MECHPCB_DASHBOARD.html`](./MECHPCB_DASHBOARD.html)：
  1. 在顶部 3D 视口点选 **`Case 01 改板前 (0.7755mm³ 穿模)`**，鼠标左键旋转展示上壳 X-Ray 半透明透视下右上角脉冲闪烁的**红色三维穿模实体**；点击 **`✂️ 一键关键剖面特写`** 切开 `MH3` 螺柱截面，再点击右侧 **`⚡ 一键切换：查看自动 ECO 修复后 (0.0000 mm³)`** 同视角实时对比干涉清零！
  2. 点选 **`开源真板: 4层295器件胸牌`** 或 **`18°机械小键盘`**，拉动右侧 **`上下壳爆炸展开滑块 (0 → 24 mm)`** 实时拉开上下壳与 PCB 展示止口与 295 颗三维器件！
- **旁白/字幕要点**：
  > “在智能硬件研发中，二维 PCB `DRC=0` 并不代表能装成产品：螺丝柱撞贴片电容、外壳壁太厚导致 Type-C 数据线插不进、高发热芯片密封积热是常态。我们基于嘉立创 EDA 专业版官方原生 `lceda-pro` CLI 与 OpenCASCADE 三维几何内核，打造了 **MechPCB Studio 板壳机电三维零干涉闭环协同智能体**。”

---

## 第 2 幕（`0:35 – 1:40`）：正常场景 —— 圆角 OLED 控制板一键生成 `25°` 桌面倾角壳 + 双制造包 + EDA 同屏预览

- **终端操作命令**：
  ```powershell
  cd D:/jlc-contest/03-mechpcb-studio
  uv run mechpcb pipeline --project "examples/boards/oled-control-panel" --out-dir "examples/case02_oled_control_panel" --topology desktop_tilt --tilt-deg 25 --pack-manufacture --backfill-shell
  ```
- **可视窗口同屏展示命令**：
  ```powershell
  uv run python scripts/open_demo_in_lceda.py --case case02
  ```
- **画面动作**：
  1. 展示终端 JSON 返回 `final_interference_mm3: 0.0`、`Gerber_JLCPCB.zip` + `BOM` + `CPL` 生成成功、`nativeShellStepSize: 345215`。
  2. 切到嘉立创 EDA 专业版窗口，点击 **视图 → 3D 外壳预览** 鼠标拖动旋转展示带壳 PCB，再展示 OpenCASCADE 导出的 `25°` 倾角底座、一体式悬臂弹性按键与 OLED 阶梯视窗渲染图。

---

## 第 3 幕（`1:40 – 2:45`）：动态碰撞与异常死穴 —— 反向驱动 `lceda-pro` 增量改板重布线（Surgical ECO）

- **终端操作命令**：
  ```powershell
  uv run mechpcb pipeline --project "examples/boards/trap-control-board" --out-dir "examples/case03_trap_diagnosis_and_guard/subcase_a_traps" --no-thermal-vents --pack-manufacture --backfill-shell
  ```
- **画面动作**：
  1. 高亮展示 `Iter 0` 自动诊断出的 **3 类装配死穴**：`J1` 内缩 `4.20 mm` 阻挡插头 `91.46 mm³`、`MH1` 贴边 `2.53 mm`、`U1 TP4056 (950mW)` 密封无散热孔。
  2. 展示前后 PCB 对比图（`ecad_pcb_before_eco.png` vs `ecad_pcb_after_eco.png`）与 3D 对比图：Agent 锁死无关走线，反向调用 `lceda-pro` 将 `J1` 推至板边并自动重连 10 段走线，开启顶盖对流百叶窗，复测**原生物理 `DRC = 0`、三维总干涉 `0.0000 mm³`**！

---

## 第 4 幕（`2:45 – 3:30`）：违反物理极限安全拦截 + 10 家全球大模型横向兼容验证

- **终端操作命令（矛盾指令安全拦截）**：
  ```powershell
  uv run mechpcb pipeline --project "examples/boards/breathing-led-555" --out-dir "examples/case03_trap_diagnosis_and_guard/subcase_b_height_guard" --max-height 6.0 --forbid-cutout --forbid-part-swap
  ```
- **画面动作**：
  1. 展示输出 `status: "REJECTED_PHYSICAL_IMPOSSIBILITY"` 与严格数学不等式证明 `Z_stack_min = 14.80 mm > 6.00 mm`，拒绝伪造穿模 CAD 并给出 **3 套量化折中方案**。
  2. 打开 [`examples/multi_model_eval/VENDOR_MATRIX_AND_RUNBOOK.md`](../examples/multi_model_eval/VENDOR_MATRIX_AND_RUNBOOK.md) 展示跨模型通用 `SKILL.md` 驱动 **Google / Anthropic / OpenAI / xAI / ByteDance / DeepSeek / Zhipu AI / Alibaba / Moonshot AI / StepFun** 横向兼容性实测全绿矩阵，收尾定格仓库地址 `https://github.com/humbertcleopatr-hash/mechpcb-studio`。
