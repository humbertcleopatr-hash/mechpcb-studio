# MechPCB Studio 机电三维零干涉闭环核验报告 —— `trap-control-board`

> **赛事标签**：`#嘉立创EDA AI生态热身赛` | **引擎版本**：`MechPCB Studio v0.2.0`

## 1. ECAD 工程提取与 2D↔3D 坐标系自动校准

| 指标项 | 实测数值 | 说明 |
| :--- | :--- | :--- |
| 嘉立创客户端版本 | `4.1.105.0339a6cd` | 官方原生 `lceda-pro` CLI 无头会话 |
| PCB 板框包络 (`rect`) | `55.35 × 35.53 × 1.60 mm` | 2 层板，圆角 `R0.0 mm`，安装孔 4 处 |
| 物理器件总数 | `19` 颗（+ `4` 安装孔） | 全部导出为真实 OpenCASCADE B-rep 实体 |
| **2D(`mil`)↔3D(`STEP mm`) 校准误差** | **`RMS = 0.00007 mm`** | 远优于 `< 0.05 mm` 精度门禁 |

## 2. MCAD 参数化结构外壳规格（面向 3D 打印 / CNC DFM）

| 结构参数 | 设定值 | 工程依据 |
| :--- | :--- | :--- |
| 壳体拓扑与倾角 | `standard` (`tilt = 0.0°`) | 紧固方式：`hybrid` |
| 成品外包络尺寸 | `59.95 × 40.13 × 16.10 mm` | Z 栈：`[-4.40, 11.70] mm` |
| 主体壁厚 / 板框装配间隙 | `2.00 mm` / `0.30 mm` | `0.4 mm` 喷嘴整数倍壁厚 + 防四角胀边卡板 |
| 上下壳公母止口配合间隙 | `XY 0.20 mm / Z 0.30 mm` | 分模面 `Z = 3.20 mm`，免支撑平铺打印 |
| 交互特征与对流散热格栅 | `悬臂按键=True` / `散热百叶=3 槽` | Type-C 外沉台 `12.8×7.0 mm`（接口壁厚 `1.0 mm`） |
| 下壳 / 上壳实体水密校验 | `is_valid = True` / `True` | 体积 `7335.4 mm³` / `7303.5 mm³` |

## 3. OpenCASCADE 三维实体布尔碰撞检测与闭环对比

| 校验维度 | 初版装壳态 (`Iter 0`) | 闭环交付态 (`Final`) | 门禁判定 |
| :--- | :---: | :---: | :---: |
| 上下壳止口闭合干涉 `(Top & Bottom)` | `0.0000 mm³` | `0.0000 mm³` | PASS |
| PCB 基板实体干涉 `(Shells & Substrate)` | `0.0000 mm³` | `0.0000 mm³` | PASS |
| **板载元器件三维干涉 `(Shells & Parts)`** | **`0.0000 mm³`** | **`0.0000 mm³`** | **PASS** |
| **外部线材插头扫掠通道 `(Plug Sweep)`** | **`91.4608 mm³`** | **`0.0000 mm³`** | **PASS** |
| **总计三维实体干涉体积** | **`91.4608 mm³`** | **`0.0000 mm³`** | **ZERO-INTERFERENCE PASS** |

## 4. 机电装配死穴诊断与反向局部改板（Surgical ECO）记录

- **装配死穴检出 (`TRAP_RECESSED_CONNECTOR` @ `J1`)**：边缘接口 J1 离 left 板边内缩达 4.20 mm (允许上限 0.65 mm)，外部数据线插头胶壳将被外壳阻挡无法插到底。
- **装配死穴检出 (`TRAP_EDGE_STARVED_HOLE` @ `MH1`)**：安装孔 MH1 中心距板边仅 2.53 mm (< 螺柱半径 3.00 mm)，常规 Ø6.0 mm 螺柱无壁厚空间。
- **装配死穴检出 (`TRAP_SEALED_THERMAL_HOTSPOT` @ `U1`)**：发热功率器件 U1 (估算热耗散 950 mW >= 500 mW) 处于全密封无散热孔壳体中，存在温升积聚风险。
- **`lceda-pro` 原生增量改板**：平移 `J1` `(290, 700) → (130.39, 700) mil`，局部拆线 `10` 段、自动绕障重连 `10` 段并重灌覆铜。
- **客户端原生 PCB DRC 复核**：物理规则违例数 = **`0`** (`physical_drc_clean = True`)。

## 5. 双平台量产交付包与 3D 外壳回填清单

- 机电中间表示：`D:/jlc-contest/03-mechpcb-studio/examples/case03_trap_diagnosis_and_guard/subcase_a_traps/iter1_eco_resolved/mecad_ir.json`
- 装配态整机 STEP：`D:/jlc-contest/03-mechpcb-studio/examples/case03_trap_diagnosis_and_guard/subcase_a_traps/iter1_eco_resolved/mcad/enclosure_assembled.step`
- 嘉立创三维猴直传打印态下壳 / 上壳 STL：`D:/jlc-contest/03-mechpcb-studio/examples/case03_trap_diagnosis_and_guard/subcase_a_traps/iter1_eco_resolved/mcad/enclosure_bottom_print.stl` / `D:/jlc-contest/03-mechpcb-studio/examples/case03_trap_diagnosis_and_guard/subcase_a_traps/iter1_eco_resolved/mcad/enclosure_top_print.stl`
- 嘉立创 PCB/SMT 制造文件 (`gerber_zip`)：`D:/jlc-contest/03-mechpcb-studio/examples/case03_trap_diagnosis_and_guard/subcase_a_traps/production_jlcpcb/Gerber_JLCPCB.zip`
- 嘉立创 PCB/SMT 制造文件 (`bom_xlsx`)：`D:/jlc-contest/03-mechpcb-studio/examples/case03_trap_diagnosis_and_guard/subcase_a_traps/production_jlcpcb/BOM_JLCSMT.xlsx`
- 嘉立创 PCB/SMT 制造文件 (`bom_csv`)：`D:/jlc-contest/03-mechpcb-studio/examples/case03_trap_diagnosis_and_guard/subcase_a_traps/production_jlcpcb/BOM_JLCSMT.csv`
- 嘉立创 PCB/SMT 制造文件 (`cpl_xlsx`)：`D:/jlc-contest/03-mechpcb-studio/examples/case03_trap_diagnosis_and_guard/subcase_a_traps/production_jlcpcb/CPL_PickAndPlace_mm.xlsx`
- 嘉立创 PCB/SMT 制造文件 (`cpl_csv`)：`D:/jlc-contest/03-mechpcb-studio/examples/case03_trap_diagnosis_and_guard/subcase_a_traps/production_jlcpcb/CPL_PickAndPlace_mm.csv`
- 嘉立创 EDA `.epcb2` 3D 外壳预览回填：`D:/jlc-contest/03-mechpcb-studio/examples/case03_trap_diagnosis_and_guard/subcase_a_traps/iter1_eco_resolved/trap-control-board/pcb/PCB1.epcb2` (`SHELL id = 3c5c2f08e2dd5782`, 原生导出校验 `278158 bytes`)
