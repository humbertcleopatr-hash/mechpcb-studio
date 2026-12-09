# MechPCB Studio —— 基于嘉立创 `.eprj3` 与 OpenCASCADE 的板壳机电三维零干涉闭环协同 Agent

`#嘉立创EDA AI生态热身赛`

> **参赛赛道**：AI Agent 赛道（**MCP Server + 跨模型通用 Skill 双模智能体架构** + 确定性机电协同求解内核）  
> **立项名称**：`MechPCB板壳三维零干涉协同智能体`（当前版本：`v0.4.0`）  
> **核心理念**：用 **OpenCASCADE 精确三维实体布尔求交 (`volume == 0.0000 mm³`)** 替代大模型“肉眼盲猜三维坐标”，打通从 **嘉立创 EDA 专业版原生 CLI (`lceda-pro` v4.1.70+，实测 `v4.1.126`) + `.eprj3` 目录工程 / `.epro2` 单文件压缩包（直读中文与带空格路径）** 到 **可制造 3D 结构外壳生成（支持圆角/异形/纯圆 `CIRCLE` 板框与 8 大类立创边缘连接器）、装配死穴诊断、二维 8 方向极坐标逃逸局部推挤改板/丝印防压焊盘跟随/立创现货矮封装替换（Surgical ECO + `.epcb2` 事务级自动回滚）、100% 通过官方 `validate.js` Schema 强校验的 Strict `LF` 原生 `.epcb2` 3D 外壳图元回填，以及嘉立创全集团六位一体制造交付包（免费打样券审计 + PCB/SMT Gerber/BOM/CPL + 三维猴 3D 打印核价 + 嘉立创面板定制 1:1 亚克力 `.DXF`/`.SVG`）** 的端到端自动化闭环。

---

## 1. 解决的真实硬件工程痛点

在嵌入式硬件与智能产品开发中，**电路设计（ECAD）** 与 **结构外壳设计（MCAD）** 长期割裂：
1. **二维 DRC 全绿 ≠ 三维能装进外壳**：PCB 在二维规则检查中 `DRC = 0`，但装入带热熔螺母柱、加强筋与上下公母止口的外壳时，四角贴片阻容/大模块极易与螺柱压环穿模干涉，高器件顶穿上盖。
2. **接口厚壁与内缩阻挡（插头插不进）**：只按 Type-C 金属舌片开孔而未在外壁铣出 `12.8 × 7.0 mm` 数据线塑胶外模沉台，或 PCB 上 Type-C 内缩离板边过远，导致外壳做出来后标准数据线根本插不到底。
3. **贴边孔与密封积热死穴**：安装孔距板边不足螺柱半径导致壁厚穿破；板载线性充电/LDO 功率芯片处于全封闭壳体无对流散热通道。
4. **跨软件手工返工繁琐**：每次结构缩体或避让微调，都需要在 EDA 与 3D CAD 之间反复手工挪元件、拆线重连、重新导出 STEP 核对。

**MechPCB Studio (`v0.4.0`)** 将嘉立创官方原生 `lceda-pro` CLI 与 Python `build123d`（OpenCASCADE 工业级 B-rep 几何内核）深度耦合，实现 **`.epro2`/`.eprj3` 无损直读 → 板壳与 1:1 定制亚克力前面板一体生成 → 三维布尔碰撞与 8 大类连接器插拔通道核验 → 装配死穴与限高冲突双向消解（天窗/矮封装替换/事务回滚兜底） → 反向驱动嘉立创 EDA 二维 8 方向增量改板重布线与丝印防压焊盘（`sch_Drc=0` & `pcb_Drc=0`） → 嘉立创全集团六位一体生态核价（免费 PCB 券 + 立创商城 C 编号 + 三维猴 + 定制面板 DXF + `.epcb2` 官方 `validate.js` 合规 3D 外壳回填）** 的全自动闭环。

---

## 2. 系统五层闭环架构

```mermaid
flowchart TD
    Input["输入: 嘉立创本地 .eprj3 工程 + 结构拓扑/限高约束"] --> Gate0["0. Z轴物理极限数学可行性门禁 (diagnostics.py)"]
    Gate0 -->|"违反物理极限且禁天窗/禁换件"| Reject["拒绝伪造穿模CAD + 输出3套量化折中方案"]
    Gate0 -->|"物理可行"| Step1["1. ECAD 机电提取与坐标标定 (ecad_bridge + lceda-pro CLI)"]
    Step1 -->|"圆角/异形板框、孔位、功耗属性 + 导出真实 PCB.step"| IR["统一机电中间表示 (mecad_ir.json, RMS < 0.0001mm)"]
    IR --> Step2["2. MCAD 参数化工业外壳生成 (build123d / OpenCASCADE)"]
    Step2 -->|"标准盒 / 25°桌面倾角壳 / 壁挂耳 + 悬臂按键 + OLED视窗 + 百叶窗"| Shells["水密上下壳实体 (.STEP / 免支撑打印态 .STL)"]
    Shells --> Step3["3. 三维 B-rep 布尔碰撞与装配死穴诊断 (interference_solver)"]
    Step1 --> Step3
    Step3 --> Gate{"3D 干涉体积 == 0.0000 mm³ ?<br>线材插拔扫掠无阻挡 ?<br>无未消解死穴 ?"}
    Gate -->|"检出螺柱碰撞 / 接口内缩 / 贴边孔 / 密封发热"| Step4["4. 反向驱动 lceda-pro 增量推挤改板与壳体自适应 (Surgical ECO)"]
    Step4 -->|"自动平移冲突器件/连接器 + 绕障重布线 + 覆铜更新 + 原生 DRC=0"| Step1
    Gate -->|"零干涉 & 原生 DRC=0 闭环通过"| Step5["5. 双生态量产包导出与 .epcb2 3D 外壳回填 (deliverable_packager)"]
    Step5 --> Pack["Gerber + BOM + CPL + STL + STEP + 嘉立创 3D 外壳同屏预览 + 核验报告"]
```

---

## 3. 环境要求与快速安装

### 3.1 前置依赖
- **嘉立创 EDA 专业版桌面客户端**：`v4.1.70+`（实测验证版本：`v4.1.105` / `v4.1.126`，确保客户端已安装以便官方 `lceda-pro` CLI 桥接通信；**纯血调用官方原生 CLI，绝不依赖旧网页扩展或第三方非官方网关**）
- **Python 环境**：Python `3.11+` / `3.12`（推荐使用 `uv` 管理虚拟环境）
- **路径与工程格式兼容**：既支持标准纯英文 `.eprj3` 目录工程，也内置无损解包沙盒**直接支持立创开源平台下载的单文件 `.epro2` 压缩包（含中文名与空格路径自动转纯 ASCII `LF` `.eprj3`）**

### 3.2 一键安装与桥接自检
```bash
git clone https://github.com/humbertcleopatr-hash/mechpcb-studio.git
cd mechpcb-studio
uv sync

# 检查嘉立创 lceda-pro CLI 桥接状态与 OpenCASCADE 内核版本
uv run mechpcb doctor

# 运行 OpenCASCADE 三维几何水密、8类连接器扫掠、圆形外壳、官方 validate.js Schema、.epro2 解包、2D 8向逃逸、定制面板 DXF 及 7 大真板回归单测 (39 项)
uv run pytest -v
```

---

## 4. 快速上手与命令行使用

### 4.1 一键端到端板壳协同闭环（含双平台生产包与 `.epcb2` 外壳回填）
```bash
# 生成 25° 桌面倾角仪器壳 + 一体式悬臂按键 + 导出 Gerber/BOM/CPL + 回填 .epcb2 3D 外壳预览
uv run mechpcb pipeline \
  --project "examples/boards/oled-control-panel" \
  --out-dir "examples/case02_oled_control_panel" \
  --topology desktop_tilt \
  --tilt-deg 25 \
  --pack-manufacture \
  --backfill-shell
```

### 4.2 分步确定性工具链（供任意大模型通过 [`skills/mechpcb-studio/SKILL.md`](./skills/mechpcb-studio/SKILL.md) 编排调用）
```bash
# 步骤 0（可选）：无损将立创开源平台下载的中文/带空格 .epro2 单文件转为纯 ASCII Strict-LF .eprj3（pipeline/extract 亦支持自动直读 .epro2）
uv run mechpcb import-epro2 --epro2 "<path/to/中文工程 V1.epro2>" --out-dir "<ascii_out_dir>"

# 步骤 1：提取 .eprj3 / .epro2 机电特征（含 LCSC Cxxxxxx 编号与 8 类接口识别）、导出真实 PCB.step 并完成 2D(mil)↔3D(mm) 坐标系标定
uv run mechpcb extract --project "<path/to/eprj3_or_epro2>" --out "<out_dir>/mecad_ir.json"

# 步骤 2：生成面向 3D 打印/CNC DFM 的参数化上下壳 (.STEP + 免支撑朝向 .STL，自动兼容矩形/圆角/异形/纯圆 CIRCLE 板框)
uv run mechpcb generate-shell --ir "<out_dir>/mecad_ir.json" --out-dir "<out_dir>/mcad"

# 步骤 3：执行 OpenCASCADE 三维实体布尔碰撞、8 类边缘连接器线材插拔扫掠与装配死穴检查
uv run mechpcb check-collision --ir "<out_dir>/mecad_ir.json" --mcad-dir "<out_dir>/mcad" --out "<out_dir>/collision_report.json"

# 步骤 4：若存在碰撞或死穴，反向调用 lceda-pro 执行二维 8 方向局部器件推挤、丝印防压焊盘跟随、绕障重布线、原生 ERC+DRC 复核与二次零干涉闭环
uv run mechpcb solve-eco --project "<path/to/eprj3_or_epro2>" --ir "<out_dir>/mecad_ir.json" --collision "<out_dir>/collision_report.json" --out-dir "<out_dir>/eco_resolved"

# 步骤 5：独立导出嘉立创 PCB/SMT 制造包 (Gerber + BOM + CPL)、1:1 定制亚克力前面板 (.DXF + .SVG) 与 .epcb2 3D 外壳回填
uv run mechpcb pack-manufacture --project "<path/to/eprj3_or_epro2>" --out-dir "<out_dir>" --ir "<out_dir>/mecad_ir.json" --mcad-manifest "<out_dir>/mcad/mcad_manifest.json" --export-panel
uv run mechpcb export-panel --ir "<out_dir>/mecad_ir.json" --out-dir "<out_dir>/panel_jlc" --mcad-manifest "<out_dir>/mcad/mcad_manifest.json"

# 步骤 6：重新生成离线 WebGL2 交互式三维爆炸/动态剖切看板网格包 (docs/mechpcb_3d_meshes.js)
uv run mechpcb build-dashboard
```

### 4.3 标准 MCP Server 原生接入（支持 Claude Code / Cursor / Google Antigravity / Trae / 豆包工作 / 嘉立创 Agent）
除通过 `SKILL.md` 调用命令行外，大模型宿主可直接挂载 `mechpcb mcp` 标准 JSON-RPC 2.0 `stdio` 服务（共暴露 `mechpcb_doctor`、`mechpcb_import_epro2`、`mechpcb_extract_ir`、`mechpcb_diagnose_feasibility_and_traps`、`mechpcb_generate_enclosure`、`mechpcb_check_3d_collision`、`mechpcb_apply_surgical_eco`、`mechpcb_pack_and_backfill`、`mechpcb_export_front_panel`、`mechpcb_run_closed_loop_pipeline` **10 个细粒度确定性工具**，运行 `uv run mechpcb mcp --print-config` 可一键输出本机配置）：
```json
{
  "mcpServers": {
    "mechpcb-studio": {
      "command": "uv",
      "args": ["--directory", "D:/jlc-contest/03-mechpcb-studio", "run", "mechpcb", "mcp"]
    }
  }
}
```

---

## 5. 三大标准测试案例实测结果展示（全量覆盖正常与异常验收场景）

### 案例 1（正常样例 2）：`breathing-led-555` —— 螺柱三维穿模检测与反向 ECO 自动推挤改板闭环
- **工程目录**：[`examples/case01_555_breathing/`](./examples/case01_555_breathing/)（报告：[`MECHPCB_REPORT.md`](./examples/case01_555_breathing/MECHPCB_REPORT.md)）
- **实测闭环**：2D↔3D 标定 `RMS = 0.00007 mm`；初版装壳检出右上角 `C2` 在二维 `DRC = 0` 下与 `MH3` 螺柱压环发生 **`0.77551 mm³`** 三维穿模 → 自动调用 `lceda-pro` 将 `C2` 向左安全推挤 `-1.158 mm` 并绕障重连 5 段铜线 → 复核原生物理 **`DRC = 0`**、三维总干涉体积 **`0.0000 mm³`**。

| 闭环前：过 `MH3` 螺柱三维剖切（`C2` 穿模 `0.7755 mm³`） | 闭环后：反向 ECO 改板后同一剖面（净空达标，`0.0000 mm³`） |
| :---: | :---: |
| ![Section Before ECO](./examples/case01_555_breathing/renders/3d_section_mh3_c2_before_eco.png) | ![Section After ECO](./examples/case01_555_breathing/renders/3d_section_mh3_c2_after_eco.png) |

---

### 案例 2（正常样例 1）：`oled-control-panel` —— `R3.0mm` 圆角板 + `25°` 桌面倾角外壳 + 悬臂按键 + 双制造包与 `.epcb2` 回填
- **工程目录**：[`examples/case02_oled_control_panel/`](./examples/case02_oled_control_panel/)（报告：[`MECHPCB_REPORT.md`](./examples/case02_oled_control_panel/MECHPCB_REPORT.md)）
- **实测闭环**：自动提取 `59.92 × 41.88 mm`（`R3.0 mm` 圆角）嵌入式 OLED 控制板（含 Type-C、AMS1117-3.3、CH32V003、0.96" OLED、双轻触按键、状态灯、4×M2.5 孔），生成壁厚 `2.0 mm`、**桌面 `25°` 倾角镂空防翘曲底座 + 一体式 3D 打印 U 型悬臂弹性按键 + OLED 阶梯倒角视窗 + 对流散热孔**；实测三维干涉 **`0.0000 mm³`**、原生 **`DRC = 0`**，一键产出 `Gerber_JLCPCB.zip` + `BOM` + `CPL` + `STL/STEP`，并将 `TPcbShell` 回填至 `.epcb2`（客户端原生导出 `345 KB` 外壳 STEP 核验通过）。

| `25°` 桌面倾角整机闭合态（悬臂按键 + OLED 视窗 + Type-C 沉台） | `25°` 桌面倾角整机爆炸图（圆角 PCB + 止口咬合） |
| :---: | :---: |
| ![Case 02 Tilted Iso](./examples/case02_oled_control_panel/renders/3d_tilted_iso.png) | ![Case 02 Exploded](./examples/case02_oled_control_panel/renders/3d_exploded_cantilever_oled.png) |

---

### 案例 3（异常样例 1 & 2）：`case03_trap_diagnosis_and_guard` —— 多重装配死穴自动修复 + 违反物理极限数学证明拦截
- **子案例 3A（异常样例 1：多重三维装配死穴自动诊断与修复）**：[`subcase_a_traps/MECHPCB_REPORT.md`](./examples/case03_trap_diagnosis_and_guard/subcase_a_traps/MECHPCB_REPORT.md)
  - 一次精准检出全部 3 类注入死穴：① `J1 (USB-C)` 离左板边内缩达 `4.20 mm`，导致外部数据线插头胶壳与外壳/基板发生 **`91.4608 mm³`** 阻挡（`pluggable = false`）；② `MH1` 距板边仅 `2.53 mm < 3.00 mm` 螺柱半径；③ `U1 (TP4056, 950 mW)` 密封无散热孔。
  - 自动反向调用 `lceda-pro` 将 `J1` 向左推挤 `-4.054 mm` 至合规板边 (`130.39 mil`) 并局部拆重连 `10` 段走线，同时将外壳切换为 `hybrid` 卡扣 + D 型切边螺柱并在 `U1` 正上方开设对流散热百叶窗；闭环复测 **`0.0000 mm³` 零干涉、`pluggable = true`、原生物理 `DRC = 0`**！
- **子案例 3B（异常样例 2：违反物理极限矛盾指令安全拦截）**：[`subcase_b_height_guard/MECHPCB_REPORT.md`](./examples/case03_trap_diagnosis_and_guard/subcase_b_height_guard/MECHPCB_REPORT.md)
  - 输入含 `6.50 mm` 高不可换连接器 `J2` 的板卡，强行要求塞入外高 `6.00 mm` 全封闭壳体且 `--forbid-cutout --forbid-part-swap`。
  - 求解器输出严格 Z 轴不等式证明：`Z_stack_min = 14.80 mm > 6.00 mm`（CNC 1.2mm 极限薄壁物理下限 `11.20 mm`），返回 `REJECTED_PHYSICAL_IMPOSSIBILITY` **拒绝输出穿模伪造模型**，并给出局部天窗 (`11.30 mm`)、卧贴替换 (`11.30 mm`) 与最小全封闭合法壳高 (`14.80 / 11.20 mm`) 三套量化折中方案。

| 修复前：`J1` 内缩 `4.20mm` 致线材外模穿模阻挡 (`91.46 mm³`) 且顶盖密封 | 修复后：自动 ECO 推 `J1` 至板边 (`0.0000 mm³`) + 增设顶盖对流百叶窗 |
| :---: | :---: |
| ![Trap Before](./examples/case03_trap_diagnosis_and_guard/renders/3d_trap_before_usbc_blocked.png) | ![Trap After](./examples/case03_trap_diagnosis_and_guard/renders/3d_trap_after_eco_resolved.png) |

---

### 扩展泛化基准集：4 个立创开源硬件平台 / GitHub 真实复杂多层开源工程零干涉实测（最高 4 层 295 器件）
- **工程目录与总报告**：[`examples/oshwhub_real_world_showcase/README.md`](./examples/oshwhub_real_world_showcase/README.md)
- **泛化实测覆盖**：直接拉取未经手工改动的 4 个真实开源硬件工程——**① 官方教程标杆 4 层 295 器件 `PROMPT BADGE` 32×8 LED 点阵胸牌**、**② `MineKey` 4 层 59 器件 `18°` 倾角热插拔机械小键盘（11 颗凯华轴座 + EC11 编码器）**、**③ `FocusBarTimer` 61 器件 `25°` 倾角进度条定时器**、**④ `Buddy ESP32-C3` 双面贴装智能终端**；全部一次达成 **`0.0000 mm³` 三维零干涉**，并向 `.epcb2` 自动合成 `7–17` 个嘉立创原生 3D 外壳/螺柱/侧开孔图元及三维猴 9600 树脂克重估价！

| 官方标杆 4 层 295 器件 `PROMPT BADGE` 整机闭合态 (`0.0000 mm³`) | `MineKey` 机械小键盘 `18°` 倾角 + 11 轴孔 + EC11 爆炸图 (`0.0000 mm³`) |
| :---: | :---: |
| ![Prompt Badge Assembled](./examples/oshwhub_real_world_showcase/renders/oshw04_badge_assembled.png) | ![MineKey Exploded](./examples/oshwhub_real_world_showcase/renders/oshw01_minekey_exploded.png) |

---

## 6. 立项目标逐项对齐验收表

| 序号 | 立项核心量化目标 | 当前状态 | 可核验运行证据路径 |
| :---: | :--- | :---: | :--- |
| 1 | **`.eprj3`/`.epro2` 机电特征精确提取、圆角/异形/纯圆 `CIRCLE` 板框识别与 2D↔3D 标定**（`RMS < 0.05 mm`） | ✅ 已达成 (`0.00007–0.00008 mm`) | `examples/case01_555_breathing/.../mecad_ir.json`、`src/mechpcb/epro2_importer.py` |
| 2 | **多拓扑可制造外壳与 8 类接口开孔生成**（标准盒 / `25°` 桌面倾角壳 / 挂耳盒 / 圆筒壳、8 类接口胶壳沉台、悬臂按键、OLED 视窗、散热百叶） | ✅ 已达成（水密流形 100% 通过） | `examples/case02_oled_control_panel/iter0_initial/mcad/`、`src/mechpcb/mcad_generator.py` |
| 3 | **OpenCASCADE 精确三维实体零干涉闭环与二维 8 方向自动 ECO 改板 + 丝印跟随**（干涉 `0.000 mm³` 且原生 `ERC = 0`、`DRC = 0` + 事务回滚保护） | ✅ 已达成 (`0.7755→0` / `91.4608→0 mm³`) | `examples/case01_555_breathing/MECHPCB_REPORT.md`、`examples/case03_trap_diagnosis_and_guard/subcase_a_traps/MECHPCB_REPORT.md` |
| 4 | **物理极限矛盾指令数学拦截 + 限高双向消解 + 嘉立创六位一体量产包（免费券审计 + 1:1 定制亚克力面板 `.DXF`/`.SVG` + 官方 `validate.js` 100% 合规 `.epcb2` 3D 外壳回填）** | ✅ 已达成 | `examples/case03_trap_diagnosis_and_guard/subcase_b_height_guard/MECHPCB_REPORT.md`、`examples/case02_oled_control_panel/panel_jlc/` |
| 5 | **≥3 个梯度复杂度测试案例（已达 3 大标准案例 + 4 大真实开源复杂工程共 7 套真板 + 39 项回归单测）与多模型厂商横向兼容实测** | ✅ 7 套真板（最高 4 层 295 器件）100% 闭环；已完成 **2 / 10 家全球厂商（`Google` `v0.4.0` + `OpenAI`）** 实测，定版 `v0.4.0` 就绪可一键横向跑满 10 家 | [`examples/oshwhub_real_world_showcase/README.md`](./examples/oshwhub_real_world_showcase/README.md)、[`examples/multi_model_eval/VENDOR_MATRIX_AND_RUNBOOK.md`](./examples/multi_model_eval/VENDOR_MATRIX_AND_RUNBOOK.md) |

---

## 7. 跨会话 / 跨 AI Agent 接力与演示索引

- **免安装离线 WebGL2 交互式三维装配/爆炸/动态剖切工作台（双击 HTML 即开，支持鼠标 360° 旋转、爆炸滑块、X/Y/Z 实时剖切与改板前后红色穿模体积一键切换）**：[`docs/MECHPCB_DASHBOARD.html`](./docs/MECHPCB_DASHBOARD.html)
- **赛事演示视频 4 幕分镜脚本与可视窗口一键启动器**：[`docs/DEMO_VIDEO_SCRIPT.md`](./docs/DEMO_VIDEO_SCRIPT.md) | [`scripts/open_demo_in_lceda.py`](./scripts/open_demo_in_lceda.py)
- **项目当前状态、架构全景与 M4 下一步行动指南**：[`docs/HANDOFF_STATUS.md`](./docs/HANDOFF_STATUS.md)
- **多模型横向兼容性评测矩阵与复制即用评测 Prompt**：[`examples/multi_model_eval/VENDOR_MATRIX_AND_RUNBOOK.md`](./examples/multi_model_eval/VENDOR_MATRIX_AND_RUNBOOK.md)
- **通用 Agent Skill 规范**：[`skills/mechpcb-studio/SKILL.md`](./skills/mechpcb-studio/SKILL.md)

## 8. 开源协议

MIT License
