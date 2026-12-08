# MechPCB Studio 机电三维零干涉闭环核验报告 —— `breathing-led-555`

> **赛事标签**：`#嘉立创EDA AI生态热身赛` | **引擎版本**：`MechPCB Studio v0.3.0`

## 1. ECAD 工程提取与 2D↔3D 坐标系自动校准

| 指标项 | 实测数值 | 说明 |
| :--- | :--- | :--- |
| 嘉立创客户端版本 | `4.1.126.e878aa07` | 官方原生 `lceda-pro` CLI 无头会话 |
| PCB 板框包络 (`rect`) | `50.77 × 35.53 × 1.60 mm` | 2 层板，圆角 `R0.0 mm`，安装孔 4 处 |
| 物理器件总数 | `19` 颗（+ `4` 安装孔） | 全部导出为真实 OpenCASCADE B-rep 实体 |
| **2D(`mil`)↔3D(`STEP mm`) 校准误差** | **`RMS = 0.00007 mm`** | 远优于 `< 0.05 mm` 精度门禁 |

## 2. MCAD 参数化结构外壳规格（面向 3D 打印 / CNC DFM）

| 结构参数 | 设定值 | 工程依据 |
| :--- | :--- | :--- |
| 壳体拓扑与倾角 | `standard` (`tilt = 0.0°`) | 紧固方式：`screw_boss` |
| 成品外包络尺寸 | `55.38 × 40.13 × 16.10 mm` | Z 栈：`[-4.40, 11.70] mm` |
| 主体壁厚 / 板框装配间隙 | `2.00 mm` / `0.30 mm` | `0.4 mm` 喷嘴整数倍壁厚 + 防四角胀边卡板 |
| 上下壳公母止口配合间隙 | `XY 0.20 mm / Z 0.30 mm` | 分模面 `Z = 3.20 mm`，免支撑平铺打印 |
| 交互特征与对流散热格栅 | `悬臂按键=True` / `散热百叶=3 槽` / `天窗=0` | Type-C 外沉台 `12.8×7.0 mm`（接口壁厚 `1.0 mm`） |
| 下壳 / 上壳实体水密校验 | `is_valid = True` / `True` | 体积 `6774.4 mm³` / `6852.6 mm³` |
| **嘉立创三维猴 3D 打印耗材与打样估算** | **9600 光敏树脂 `16.08 g` (`≈ ¥10.00`)** | PA12 尼龙 `13.76 g` / FDM PLA `16.90 g`（总体积 `13.63 cm³`） |

## 3. OpenCASCADE 三维实体布尔碰撞检测与闭环对比

| 校验维度 | 初版装壳态 (`Iter 0`) | 闭环交付态 (`Final`) | 门禁判定 |
| :--- | :---: | :---: | :---: |
| 上下壳止口闭合干涉 `(Top & Bottom)` | `0.0000 mm³` | `0.0000 mm³` | PASS |
| PCB 基板实体干涉 `(Shells & Substrate)` | `0.0000 mm³` | `0.0000 mm³` | PASS |
| **板载元器件三维干涉 `(Shells & Parts)`** | **`0.7755 mm³`** | **`0.0000 mm³`** | **PASS** |
| **外部线材插头扫掠通道 `(Plug Sweep)`** | **`0.0000 mm³`** | **`0.0000 mm³`** | **PASS** |
| **总计三维实体干涉体积** | **`0.7755 mm³`** | **`0.0000 mm³`** | **ZERO-INTERFERENCE PASS** |

## 4. 机电装配死穴诊断与反向局部改板（Surgical ECO）记录

- **三维实体碰撞定位 (`C2`)**：与 `boss_collar_interference@MH3` 干涉 **`0.7755 mm³`**，推挤向量 `(dx = -1.158 mm, dy = +0.000 mm)`。
- **`lceda-pro` 原生增量改板**：平移 `C2` `(1705, 1240) → (1659.41, 1240) mil`，局部拆线 `5` 段、自动绕障重连 `5` 段并重灌覆铜。
- **客户端原生 ERC / PCB DRC 双重复核**：PCB 物理规则违例数 (`pcb_Drc`) = **`0`** (`physical_drc_clean = True`)，原理图原生 ERC (`sch_Drc`) 违例数 = **`0`** (`erc_clean = True`)。

## 5. 双平台量产交付包与 3D 外壳回填清单

- 机电中间表示：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/iter1_eco_resolved/mecad_ir.json`
- 装配态整机 STEP：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/iter1_eco_resolved/mcad/enclosure_assembled.step`
- 嘉立创三维猴直传打印态下壳 / 上壳 STL：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/iter1_eco_resolved/mcad/enclosure_bottom_print.stl` / `D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/iter1_eco_resolved/mcad/enclosure_top_print.stl`
- 嘉立创 PCB/SMT 制造文件 (`gerber_zip`)：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/production_jlcpcb/Gerber_JLCPCB.zip`
- 嘉立创 PCB/SMT 制造文件 (`bom_xlsx`)：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/production_jlcpcb/BOM_JLCSMT.xlsx`
- 嘉立创 PCB/SMT 制造文件 (`bom_csv`)：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/production_jlcpcb/BOM_JLCSMT.csv`
- 嘉立创 PCB/SMT 制造文件 (`cpl_xlsx`)：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/production_jlcpcb/CPL_PickAndPlace_mm.xlsx`
- 嘉立创 PCB/SMT 制造文件 (`cpl_csv`)：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/production_jlcpcb/CPL_PickAndPlace_mm.csv`
- 嘉立创 EDA `.epcb2` 完整原生 3D 外壳回填：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/iter1_eco_resolved/breathing-led-555/pcb/PCB1.epcb2` (`SHELL id = e44955d5ee8a19ba`, 合成 `17` 个原生 3D 壳体/螺柱/开孔图元, 原生导出校验 `658325 bytes`)
