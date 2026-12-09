# MechPCB Studio 机电三维零干涉闭环核验报告 —— `oled-control-panel`

> **赛事标签**：`#嘉立创EDA AI生态热身赛` | **引擎版本**：`MechPCB Studio v0.4.0`

## 1. ECAD 工程提取与 2D↔3D 坐标系自动校准

| 指标项 | 实测数值 | 说明 |
| :--- | :--- | :--- |
| 嘉立创客户端版本 | `4.1.126.e878aa07` | 官方原生 `lceda-pro` CLI 无头会话 |
| PCB 板框包络 (`rounded_rect`) | `59.92 × 41.88 × 1.60 mm` | 2 层板，圆角 `R3.0 mm`，安装孔 4 处 |
| 物理器件总数 | `15` 颗（+ `4` 安装孔） | 全部导出为真实 OpenCASCADE B-rep 实体 |
| **2D(`mil`)↔3D(`STEP mm`) 校准误差** | **`RMS = 0.00008 mm`** | 远优于 `< 0.05 mm` 精度门禁 |

## 2. MCAD 参数化结构外壳规格（面向 3D 打印 / CNC DFM）

| 结构参数 | 设定值 | 工程依据 |
| :--- | :--- | :--- |
| 壳体拓扑与倾角 | `desktop_tilt` (`tilt = 25.0°`) | 紧固方式：`screw_boss` |
| 成品外包络尺寸 | `64.52 × 46.48 × 36.28 mm` | Z 栈：`[-26.08, 10.20] mm` |
| 主体壁厚 / 板框装配间隙 | `2.00 mm` / `0.30 mm` | `0.4 mm` 喷嘴整数倍壁厚 + 防四角胀边卡板 |
| 上下壳公母止口配合间隙 | `XY 0.20 mm / Z 0.30 mm` | 分模面 `Z = 3.20 mm`，免支撑平铺打印 |
| 交互特征与对流散热格栅 | `悬臂按键=True` / `散热百叶=1 槽` / `天窗=0` | Type-C 外沉台 `12.8×7.0 mm`（接口壁厚 `1.0 mm`） |
| 下壳 / 上壳实体水密校验 | `is_valid = True` / `True` | 体积 `8623.7 mm³` / `6746.0 mm³` |
| **嘉立创三维猴 3D 打印耗材与打样估算** | **9600 光敏树脂 `18.14 g` (`≈ ¥10.88`)** | PA12 尼龙 `15.52 g` / FDM PLA `19.06 g`（总体积 `15.37 cm³`） |

## 3. OpenCASCADE 三维实体布尔碰撞检测与闭环对比

| 校验维度 | 初版装壳态 (`Iter 0`) | 闭环交付态 (`Final`) | 门禁判定 |
| :--- | :---: | :---: | :---: |
| 上下壳止口闭合干涉 `(Top & Bottom)` | `0.0000 mm³` | `0.0000 mm³` | PASS |
| PCB 基板实体干涉 `(Shells & Substrate)` | `0.0000 mm³` | `0.0000 mm³` | PASS |
| **板载元器件三维干涉 `(Shells & Parts)`** | **`0.0000 mm³`** | **`0.0000 mm³`** | **PASS** |
| **外部线材插头扫掠通道 `(Plug Sweep)`** | **`0.0000 mm³`** | **`0.0000 mm³`** | **PASS** |
| **总计三维实体干涉体积** | **`0.0000 mm³`** | **`0.0000 mm³`** | **ZERO-INTERFERENCE PASS** |

## 5. 嘉立创全集团六位一体生态制造就绪度与一站式核价

| 生态环节 | 就绪判定 / 规格明细 | 参考打样成本 / 说明 |
| :--- | :--- | :--- |
| **① 嘉立创 PCB 免费打样券资格** | ✅ **符合免费打样券** (`59.92×41.88 mm`, 2 层) | `≈ ¥0.00`（符合嘉立创 ≤100×100mm 2层板每月免费打样券规范（板费 ≈ ¥0.00）） |
| **② 立创商城 / 嘉立创 SMT 贴片编码** | 已绑定 `Cxxxxxx` 现货编号 `0 / 15` 颗 (`0.0%`) | 示例：待立创商城 BOM 一键配单 |
| **③ 嘉立创三维猴 3D 打印外壳** | 9600 光敏树脂 `18.14 g` / PA12 尼龙 `15.52 g` / PLA `19.06 g` | **树脂 `≈ ¥10.88`** / 尼龙 `≈ ¥17.07` |
| **④ 嘉立创 EDA `.epcb2` 原生 3D 外壳** | Strict `LF` + 官方 `validate.js` Schema 100% 合规 | 已回填至 `.epcb2` 可直传嘉立创外壳商城 |
| **⑤ 嘉立创面板定制 (亚克力/PET)** | `60.52×42.48 mm`（激光开孔 `2` 处 + 透明视窗 `2` 处） | `≈ ¥15.00`（1.5mm / 2.0mm 嘉立创定制透明亚克力背印面板（视窗留白透明 + 底色丝印遮光）） |
| **⑥ 硬件整机一站式打样总估算** | **裸板 + 三维猴光敏树脂外壳 `≈ ¥10.88`** | 含定制亚克力前面板全套 **`≈ ¥25.88`** |

## 6. 双平台量产交付包、定制面板 DXF 与 3D 外壳回填清单

- 机电中间表示：`D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/iter0_initial/mecad_ir.json`
- 装配态整机 STEP：`D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/iter0_initial/mcad/enclosure_assembled.step`
- 嘉立创三维猴直传打印态下壳 / 上壳 STL：`D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/iter0_initial/mcad/enclosure_bottom_print.stl` / `D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/iter0_initial/mcad/enclosure_top_print.stl`
- 嘉立创面板定制 1:1 激光切割工程图 (`DXF` / `SVG`)：`D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/panel_jlc/front_panel_acrylic.dxf` / `D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/panel_jlc/front_panel_preview.svg`
- 嘉立创 PCB/SMT 制造文件 (`gerber_zip`)：`D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/production_jlcpcb/Gerber_JLCPCB.zip`
- 嘉立创 PCB/SMT 制造文件 (`bom_xlsx`)：`D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/production_jlcpcb/BOM_JLCSMT.xlsx`
- 嘉立创 PCB/SMT 制造文件 (`bom_csv`)：`D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/production_jlcpcb/BOM_JLCSMT.csv`
- 嘉立创 PCB/SMT 制造文件 (`cpl_xlsx`)：`D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/production_jlcpcb/CPL_PickAndPlace_mm.xlsx`
- 嘉立创 PCB/SMT 制造文件 (`cpl_csv`)：`D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/production_jlcpcb/CPL_PickAndPlace_mm.csv`
- 嘉立创 EDA `.epcb2` 完整原生 3D 外壳回填：`D:/jlc-contest/03-mechpcb-studio/examples/case02_oled_control_panel/eprj3_with_3d_shell/oled-control-panel/pcb/PCB1.epcb2` (`SHELL id = bc81cae3ad5a26cf`, 合成 `16` 个原生 3D 壳体/螺柱/开孔图元, 原生导出校验 `653039 bytes`)
