# MechPCB Studio 机电三维零干涉闭环核验报告 —— `breathing-led-555`

> **赛事标签**：`#嘉立创EDA AI生态热身赛` | **引擎版本**：`MechPCB Studio v0.1.0`

## 1. ECAD 工程提取与 2D↔3D 坐标系自动校准

| 指标项 | 实测数值 | 说明 |
| :--- | :--- | :--- |
| 嘉立创客户端版本 | `4.1.105.0339a6cd` | 官方原生 `lceda-pro` CLI 无头会话 |
| PCB 板框包络 | `50.77 × 35.53 × 1.60 mm` | 2 层板，含 4 处 `M2.5` 安装孔 |
| 物理器件总数 | `19` 颗（+ `4` 安装孔） | 全部导出为真实 OpenCASCADE B-rep 实体 |
| **2D(`mil`)↔3D(`STEP mm`) 校准误差** | **`RMS = 0.00007 mm`** | 远优于 `< 0.05 mm` 精度门禁 |

## 2. MCAD 参数化结构外壳规格（面向 3D 打印 / CNC DFM）

| 结构参数 | 设定值 | 工程依据 |
| :--- | :--- | :--- |
| 成品外包络尺寸 | `55.38 × 40.13 × 16.10 mm` | Z 栈：`[-4.40, 11.70] mm` |
| 主体壁厚 / 板框装配间隙 | `2.00 mm` / `0.30 mm` | `0.4 mm` 喷嘴整数倍壁厚 + 防四角胀边卡板 |
| 上下壳公母止口配合间隙 | `XY 0.20 mm / Z 0.30 mm` | 分模面与 Type-C 中心线对齐 (`Z = 3.20 mm`)，免支撑打印 |
| 四角热熔螺母柱 + 上盖压板柱 | `OD Ø6.0 mm / ID Ø3.6 mm` | 根部十字抗剪加强筋 + 上下双向夹持 PCB 定位孔 |
| Type-C 接口及插头胶壳沉台 | 通孔 `9.6×3.8` + 外沉台 `12.8×7.0 mm` | 接口处局部壁厚减薄至 `1.0 mm`，确保外部数据线 100% 插到底 |
| 下壳 / 上壳实体水密校验 | `is_valid = True` / `True` | 体积 `6786.4 mm³` / `6872.4 mm³` |

## 3. OpenCASCADE 三维实体布尔碰撞检测与反向 ECO 闭环对比

| 校验维度 | 初版装壳态 (`Iter 0`) | 闭环交付态 (`Final`) | 门禁判定 |
| :--- | :---: | :---: | :---: |
| 上下壳止口闭合干涉 `(Top & Bottom)` | `0.0000 mm³` | `0.0000 mm³` | PASS |
| PCB 基板实体干涉 `(Shells & Substrate)` | `0.0000 mm³` | `0.0000 mm³` | PASS |
| **板载元器件三维干涉 `(Shells & Parts)`** | **`0.7755 mm³`** | **`0.0000 mm³`** | **PASS** |
| 外部线材插头扫掠通道 `(Plug Sweep)` | `0.0000 mm³` | `0.0000 mm³` | PASS |
| **总计三维实体干涉体积** | **`0.7755 mm³`** | **`0.0000 mm³`** | **ZERO-INTERFERENCE PASS** |

## 4. 自动触发的反向局部改板（Surgical PCB ECO）执行记录

- **碰撞根因诊断**：
  - 器件 `C2` (`C0603`) 在二维 PCB 中满足电气间距 (`2D DRC = 0`)，但在三维装配中与 `boss_collar_interference@MH3` 发生实体穿模 **`0.7755 mm³`**；求解器自动计算无障碍推挤向量 `(dx = -1.158 mm, dy = +0.000 mm)`。
- **原生 `lceda-pro` CLI 局部增量执行明细**：
  - 平移 `C2`：`(1705, 1240) mil` → `(1659.41, 1240) mil`；局部拆除受影响铜线 `5` 段，自动避障重连 `5` 段并重灌 `GND` 覆铜（其余全部器件与走线 100% 原位保留）。
- **客户端原生 PCB DRC 复核**：物理规则违例数 = **`0`** (`physical_drc_clean = True`)。

## 5. 交付产物清单

- 最终机电中间表示：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/iter1_eco_resolved/mecad_ir.json`
- 最终 PCB 三维模型：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/iter1_eco_resolved/PCB.step`
- 装配态整机 STEP（可导入嘉立创 EDA 3D 外壳预览）：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/iter1_eco_resolved/mcad/enclosure_assembled.step`
- 免支撑打印态下壳 STL（嘉立创三维猴直传）：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/iter1_eco_resolved/mcad/enclosure_bottom_print.stl`
- 免支撑打印态上壳 STL（顶面朝下平铺）：`D:/jlc-contest/03-mechpcb-studio/examples/case01_555_breathing/iter1_eco_resolved/mcad/enclosure_top_print.stl`
