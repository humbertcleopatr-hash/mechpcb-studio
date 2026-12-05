# MechPCB Studio —— 基于嘉立创 `.eprj3` 与 OpenCASCADE 的板壳机电三维零干涉闭环协同 Agent

> **参赛话题标签**：`#嘉立创EDA AI生态热身赛`  
> **参赛赛道**：AI Agent 赛道（独立 CLI 确定性几何内核 + 跨大模型标准化 `SKILL.md`）  
> **当前版本**：`v0.1.0`（已跑通 `.eprj3` 机电提取 → 参数化建壳 → OpenCASCADE 3D 布尔求交 → 反向驱动 `lceda-pro` 局部推挤重布线闭环）

---

## 一、项目定位：解决“板子能打样，装不进外壳”的最后一公里痛点

在硬件研发中，**电路板设计（ECAD）** 与 **三维结构外壳设计（MCAD）** 长期割裂。电子工程师使用嘉立创 EDA 专业版完成 PCB 并通过二维 `DRC == 0` 后，往往在整机装配时遭遇三类典型物理翻车：

1. **接口厚壁阻挡**：仅按 Type-C / FPC 金属舌片开孔而未预留线材插头塑胶外模（Overmould，`~12.8 × 7.0 mm`）沉台，导致 `2.0 mm` 外壳壁厚阻挡数据线插到底；
2. **隐蔽三维空间穿模**：安装孔周边贴片阻容在二维版图上完全满足安全间距（`2D DRC == 0`），但装入含热熔螺母柱、压板立柱或加强筋的 3D 外壳时发生实体干涉，或高器件顶穿上盖；
3. **动态改版返工剧烈**：当面临整机缩体、更换螺柱规格或接口移位时，需在 EDA 与 3D CAD 间反复手动量尺寸、挪器件、拆铜重连与重新导出 STEP 核验。

**`MechPCB Studio`** 将 **嘉立创 EDA 专业版官方原生 CLI（`lceda-pro` v4.1.70+）**、**本地 `.eprj3` 目录工程** 与 **OpenCASCADE 工业级 B-rep 几何内核（`build123d`）** 深度打通，实现从电路板到可制造 3D 结构外壳的**双向自动化零干涉闭环**。

---

## 二、`v0.1` 真实闭环运行实测展示（Case 01：锂电 Type-C 555 呼吸灯整机）

以下结果均由本仓库代码在嘉立创 EDA 专业版 `v4.1.105` + `build123d 0.13.0` 上端到端自动生成（完整工程与数据见 [`examples/case01_555_breathing`](./examples/case01_555_breathing)）：

### 1. 板壳三维爆炸图与 Type-C 插头外胶壳沉台避让

| 整机三维爆炸装配图（下壳 + PCB + 上壳） | 闭合态 Type-C 外胶壳沉台（`12.8×7.0 mm` 减薄至 `1.0 mm` 壁厚） |
| :---: | :---: |
| ![3D Exploded Isometric](examples/case01_555_breathing/renders/3d_exploded_iso.png) | ![3D Mated USB-C Port](examples/case01_555_breathing/renders/3d_mated_usbc_port.png) |

### 2. 三维螺柱碰撞精准检出 → 反向驱动 `lceda-pro` 局部推挤重布线（Surgical ECO）

在初版 PCB 中，去耦电容 `C2` 距右上角安装孔 `MH3` 中心 `3.43 mm`，**二维电气间距完全合法（`2D DRC == 0`）**；但装入含 `Ø6.0 mm` 双向夹持螺柱的 3D 外壳时，OpenCASCADE 精确布尔求交检出 `C2` 与上盖压板螺柱发生 **`0.7755 mm³` 实体穿模**：

| 阶段 | 过 `MH3` 安装孔中心正交三维剖面图 (`Y = 31.50 mm`) | 嘉立创 EDA 原生二维 PCB 版图渲染 |
| :---: | :---: | :---: |
| **修复前 (`Iter 0`)**<br>2D `DRC = 0`<br>3D 干涉 = **`0.7755 mm³`** | ![Before ECO 3D Section](examples/case01_555_breathing/renders/3d_section_mh3_c2_before_eco.png) | ![Before ECO PCB](examples/case01_555_breathing/renders/ecad_pcb_before_eco.png) |
| **自动 ECO 后 (`Iter 1`)**<br>原生 2D 物理 `DRC = 0`<br>3D 干涉 = **`0.0000 mm³`** | ![After ECO 3D Section](examples/case01_555_breathing/renders/3d_section_mh3_c2_after_eco.png) | ![After ECO PCB](examples/case01_555_breathing/renders/ecad_pcb_after_eco.png) |

> **自动闭环动作明细**：求解器定位冲突位号 `C2` 并计算无障碍推挤向量 `(dx = -1.158 mm, dy = 0)` → 调用 `lceda-pro` CLI 将 `C2` 从 `(1705, 1240) mil` 平移至 `(1659.41, 1240) mil` → 仅局部拆除受影响的 `5` 段铜线并自动评估焊盘半径/异网铜线完成 U/L 型绕障重连与 `GND` 覆铜重灌（其余 18 颗器件与逾百段铜线 100% 原位锁定保留） → 复测客户端原生物理 **`DRC == 0`** 且新版三维实体总干涉体积 **`== 0.0000 mm³`**！

---

## 三、系统闭环架构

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

## 四、环境要求与快速安装

### 1. 前置依赖
- **嘉立创 EDA 专业版桌面客户端**：`v4.1.70+`（实测版本：`4.1.105.0339a6cd`），全程仅使用官方原生 `lceda-pro` / `easyeda-pro` CLI 与本地 `.eprj3` 文件夹工程。
- **Python 环境**：Python `3.11 – 3.13`（推荐 `uv` 一键创建虚拟环境并安装 `build123d` / `OpenCASCADE`）。
- **路径约束**：`.eprj3` 工程须位于纯英文无空格路径下。

### 2. 安装步骤

```bash
git clone https://github.com/humbertcleopatr-hash/mechpcb-studio.git
cd mechpcb-studio
uv sync --python 3.12
uv run mechpcb doctor
```

### 3. 安装跨模型通用 Agent Skill

将 [`skills/mechpcb-studio`](./skills/mechpcb-studio) 复制或软链接至你的 AI Agent 技能目录（支持 Google Antigravity、Claude Code、Codex、Trae、Cursor 及嘉立创 Agent 等宿主）：

```bash
# 示例：安装到通用 .agents/skills 目录
cp -r skills/mechpcb-studio ~/.agents/skills/mechpcb-studio
```

---

## 五、命令行使用说明

```bash
# 1. 检查官方 lceda-pro CLI 桥接状态与 OpenCASCADE 几何内核版本
uv run mechpcb doctor

# 2. 从 .eprj3 提取机电特征 IR 并导出真实 PCB.step（含 2D<->3D 坐标系自动校准）
uv run mechpcb extract --project "<path/to/board_dir>" --out "<out_dir>/mecad_ir.json"

# 3. 基于机电 IR 参数化生成可 3D 打印上下壳（装配态 .STEP + 免支撑平铺打印态 .STL）
uv run mechpcb generate-shell --ir "<out_dir>/mecad_ir.json" --out-dir "<out_dir>/mcad"

# 4. 执行 OpenCASCADE 三维实体布尔碰撞与插头拔插通道扫掠检测
uv run mechpcb check-collision --ir "<out_dir>/mecad_ir.json" --mcad-dir "<out_dir>/mcad" --out "<out_dir>/collision_report.json"

# 5. 一键运行“提取 -> 建壳 -> 3D 碰撞检测 -> 反向 lceda-pro 局部改板 ECO -> 零干涉复验”全闭环
uv run mechpcb pipeline --project "<path/to/board_dir>" --out-dir "<out_dir>"
```

---

## 六、立项目标验收表与大模型兼容性实测记录

### 1. 目标验收对齐表

| 序号 | 立项核心量化目标 | 验收核验指标 | 当前实测结果 | 状态 |
| :---: | :--- | :--- | :--- | :---: |
| 1 | `.eprj3` 机电几何提取、STEP 导出与 2D↔3D 坐标系自动校准 | 轮廓/孔位/器件包围盒对齐误差 `< 0.05 mm` | `RMS = 0.00007 mm` | ✅ 已达成 |
| 2 | 参数化工业级上下壳自动生成（止口、加强筋螺柱、Type-C 胶壳沉台、导光/按键孔） | B-rep 水密流形实体门禁 `PASS` | `bottom/top PASS`（`55.38×40.14×16.10 mm`） | ✅ 已达成 |
| 3 | OpenCASCADE 精确三维布尔零干涉核验（上下壳 + 板壳 + 插头拔插扫掠体） | 最终交付态干涉体积 `== 0.000 mm³` | `0.0000 mm³`，插头扫掠零阻挡 | ✅ 已达成 |
| 4 | 动态碰撞触发反向驱动 `lceda-pro` 局部推挤器件与增量重布线 ECO | 改版后客户端原生 `DRC == 0` 且三维干涉清零 | `0.7755 → 0.0000 mm³`，原生物理 `DRC = 0` | ✅ 已达成 |
| 5 | ≥3 个复杂度梯度标准测试案例与 ≥4 家大模型厂商横向兼容实测 | 提供完整输入、运行命令、模型版本与日志 | Case 01 已归档；Case 02/03 与多模型横向验证推进中 (M3/M4) | 🔄 持续推进 |

### 2. 可复现大模型实测日志索引

| 厂商 | 模型名称与宿主环境 | 测试样例 | 运行命令 | 实测结果与报告路径 |
| :--- | :--- | :--- | :--- | :--- |
| Google | Gemini 4 Carbon (High) @ Google Antigravity | Case 01: `breathing-led-555.eprj3`（锂电 Type-C 555 呼吸灯板壳协同与螺柱干涉自动 ECO） | `uv run mechpcb pipeline --project "../01-cli-warmup/breathing-led-555" --out-dir "examples/case01_555_breathing"` | ✅ 通过（`0.7755 → 0.0000 mm³`, `DRC = 0`），详见 [`MECHPCB_REPORT.md`](./examples/case01_555_breathing/MECHPCB_REPORT.md) |

---

## 七、开源许可

本项目基于 [MIT License](./LICENSE) 开源，知识产权归创作者所有，并授权嘉立创赛事主办方免费用于 `#嘉立创EDA AI生态热身赛` 赛事宣传与技术展示。
