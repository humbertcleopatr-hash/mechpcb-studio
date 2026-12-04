# MechPCB Studio —— 基于嘉立创 `.eprj3` 与 OpenCASCADE 的板壳机电三维零干涉闭环协同 Agent

> **参赛话题标签**：`#嘉立创EDA AI生态热身赛`  
> **参赛赛道**：AI Agent 赛道  
> **当前版本**：`v0.1.0`（M1 初代端到端可运行闭环原型）

---

## 一、项目简介与解决的工程痛点

在硬件产品研发中，**电路板设计（ECAD）** 与 **结构外壳设计（MCAD）** 长期割裂。电子工程师使用嘉立创 EDA 专业版完成 PCB 设计并顺利通过二维 `DRC == 0` 后，往往仍会在整机装配阶段遭遇严重的三维物理翻车：

1. **接口厚壁阻挡**：仅按 Type-C / USB / FPC 金属舌片尺寸在外壳开孔，未预留外部线材插头塑胶外模（Overmould，`~12.8 × 7.0 mm`）沉台避让，导致 `2.0 mm` 壁厚外壳使数据线无法插到底；
2. **隐蔽三维空间干涉**：四角安装孔在二维版图上与贴片阻容无电气间距违例（`2D DRC == 0`），但装入带热熔螺母柱、压板凸台或十字抗剪加强筋的 3D 外壳时发生实体穿模，或高器件顶穿上盖；
3. **动态改版返工剧烈**：当面临整机缩体、更换安装螺柱规格或接口移位时，工程师被迫在 EDA 与三维 CAD 软件之间反复手工测量、推挤器件、重连铜线与重新导出 STEP 核验。

**`MechPCB Studio`** 将 **嘉立创 EDA 专业版原生 CLI（`lceda-pro` v4.1.70+）**、**本地 `.eprj3` 工程** 与 **OpenCASCADE 工业级 B-rep 实体几何内核（`build123d`）** 深度打通，提供**确定性命令行内核 + 跨大模型通用 Agent Skill**：

- 从 `.eprj3` 自动提取板框、安装孔、板边连接器、按键/指示灯与双面器件三维包络，联动导出真实 `PCB.step` 并完成 **2D (`mil`) ↔ 3D STEP (`mm`) 坐标系自动校准**；
- 基于面向 3D 打印 / CNC 的 DFM 规范，参数化生成含上下止口（Rabbet Lip）、十字加强筋螺丝柱、板面压紧定位环、Type-C 插头外胶壳避让沉台、按键操作孔与导光孔的上下壳（`.STEP` + 免支撑打印态 `.STL`）；
- 执行 **OpenCASCADE 精确三维实体布尔求交检测**（上下壳闭合干涉、板壳装配干涉、逐器件包络定位、外部线材插头拔插扫掠通道核验）；
- 当检测到三维实体碰撞时，支持**反向驱动 `lceda-pro` CLI 执行局部增量改板（ECO）**：在锁定无关器件与走线的前提下，自动推挤冲突器件、拆除并重连局部受影响铜线、重灌铺铜、复核客户端原生 `DRC == 0`，再重跑三维布尔求交直至 **`3D 干涉体积 == 0.000 mm³`**！

---

## 二、系统闭环架构

```mermaid
flowchart TD
    A["输入: 嘉立创 .eprj3 工程 + 整机结构约束"] --> B["1. ecad_bridge: 原生 lceda-pro CLI 提取机电特征 + 导出 PCB.step"]
    B --> C["统一机电中间表示 mecad_ir.json (自动校准 2D mil ↔ 3D mm 坐标变换)"]
    C --> D["2. mcad_generator: OpenCASCADE (build123d) 参数化生成上下壳 (.STEP / .STL)"]
    B --> E["3. interference_solver: 三维实体布尔求交核验 (板壳 + 逐器件 + 插头扫掠通道)"]
    D --> E
    E --> F{"3D 干涉体积 == 0.000 mm³ ?"}
    F -->|"发现碰撞 (精确定位涉事位号与推挤向量)"| G["4. 双向协同 ECO: 调用 lceda-pro CLI 局部推挤器件 + 拆线重连 + 原生 DRC 复核"]
    G --> B
    F -->|"零干涉 & 原生 ERC/DRC == 0"| H["5. 输出: 更新后 .eprj3 + 打印态 STL + 装配态 STEP + 多视角/剖面核验报告"]
```

---

## 三、环境要求与快速安装

### 1. 前置依赖
- **嘉立创 EDA 专业版桌面客户端**：`v4.1.70` 及以上（实测环境：`D:/LCEDA/Professional/lceda-pro.exe` `v4.1.105`），全程仅使用官方原生 CLI 与 `.eprj3` 目录工程。
- **Python 环境**：Python `3.11 – 3.13`（推荐通过 `uv` 管理，`build123d` / `OpenCASCADE` 自动解析）。
- **路径规范**：`.eprj3` 工程须置于纯英文无空格路径下（如 `D:/jlc-contest/...`）。

### 2. 安装步骤

```powershell
cd D:\jlc-contest\03-mechpcb-studio
uv sync --python 3.12
```

验证 CLI 可用性：

```powershell
uv run mechpcb --help
```

---

## 四、核心运行命令与工作流

```powershell
# 1. 从嘉立创 .eprj3 工程提取机电特征 IR 并通过官方 lceda-pro CLI 导出真实 PCB.step
uv run mechpcb extract --project "D:/jlc-contest/01-cli-warmup/breathing-led-555" --out "examples/case01_555_breathing/mecad_ir.json"

# 2. 基于机电 IR 参数化生成可 3D 打印上下壳 (.STEP + 免支撑打印态 .STL)
uv run mechpcb generate-shell --ir "examples/case01_555_breathing/mecad_ir.json" --out-dir "examples/case01_555_breathing/mcad"

# 3. 执行 OpenCASCADE 精确三维实体布尔碰撞检测（板壳 + 逐器件 + 插头拔插通道）
uv run mechpcb check-collision --ir "examples/case01_555_breathing/mecad_ir.json" --mcad-dir "examples/case01_555_breathing/mcad" --out "examples/case01_555_breathing/collision_report.json"

# 4. 一键运行“提取 -> 建壳 -> 3D 碰撞检测 -> 反向驱动 lceda-pro 推挤重布线 ECO -> 零干涉复验”全闭环
uv run mechpcb pipeline --project "D:/jlc-contest/01-cli-warmup/breathing-led-555" --out-dir "examples/case01_555_breathing"
```

---

## 五、立项目标对齐与验收表（持续更新）

| 序号 | 核心量化目标 | 核验指标 | 当前状态 (`v0.1`) |
| :---: | :--- | :--- | :---: |
| 1 | `.eprj3` 机电几何提取、STEP 导出与 2D↔3D 坐标系自动对齐 | 轮廓/孔位/器件包围盒误差 `< 0.05 mm` | ✅ 已通过 (`RMS = 0.00007 mm`) |
| 2 | 参数化工业级上下壳自动生成（止口、加强筋螺柱、Type-C 胶壳沉台、导光/按键孔） | B-rep 水密流形实体校验 `PASS` | ✅ 已通过 (`bottom/top PASS`) |
| 3 | OpenCASCADE 精确三维布尔零干涉核验（上下壳 + 板壳 + 插头拔插扫掠体） | 最终交付态干涉体积 `== 0.000 mm³` | ✅ 已通过 (`0.0000 mm³`) |
| 4 | 动态碰撞触发反向驱动 `lceda-pro` 局部推挤器件与增量重布线 ECO | 改版后客户端原生 `DRC == 0` 且三维干涉清零 | ✅ 已通过 (`0.7755 → 0.0000 mm³`, 物理 `DRC = 0`) |
| 5 | 跨大模型 Agent Skill 标准化封装与多模型横向实测 | 兼容 Antigravity / Claude Code / Codex / Trae 等宿主 | ✅ Skill 已就绪 (`skills/mechpcb-studio/SKILL.md`) |

---

## 六、开源协议

本项目采用 [MIT License](./pyproject.toml) 开源，知识产权归创作者所有，并授权嘉立创赛事主办方免费用于 `#嘉立创EDA AI生态热身赛` 宣传展示。
