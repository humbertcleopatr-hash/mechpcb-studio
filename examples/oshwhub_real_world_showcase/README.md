# 立创开源硬件平台 / GitHub 真实复杂开源工程零干涉泛化基准集 (`oshwhub_real_world_showcase`)

`#嘉立创EDA AI生态热身赛` | **引擎版本**：`MechPCB Studio v0.3.0`

除仓库内置的三大标准验收案例（Case 01 / Case 02 / Case 03A+3B）外，为验证 **MechPCB Studio** 在**未经人工清洗的第三方真实复杂多层开源硬件工程**上的泛化可靠性，我们直接拉取了 **4 个代表性真实开源项目（最高达 4 层板、295 颗双面高密度器件）** 执行全自动板壳生成、OpenCASCADE 三维布尔碰撞检测与嘉立创 `.epcb2` 完整原生 3D 外壳图元（`TPcbShell` + `TPcbBoss` + `TPcbCrease` + `TPcbShellEntity`）回填：

## 1. 四大真实开源复杂工程实测总表

| 项目名称 | 层数 / 器件数 | 板框尺寸 (mm) | 外壳拓扑 | 坐标标定 RMS | 三维布尔总干涉 | 原生 `.epcb2` 3D 图元 | 三维猴 9600 树脂克重/估价 | 核验报告 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **PROMPT BADGE 四层 295 器件 32×8 LED 点阵胸牌（官方标杆板）** | `4 层` / **`295 颗`** | `96.49 × 49.50 × 1.69` | `standard` | `0.00000 mm` | **`0.0000 mm³` (PASS)** | `7 个` (`521 KB` STEP) | `29.6 g` (`≈ ¥17.8`) | [MECHPCB_REPORT.md](./prompt-badge-4layer/MECHPCB_REPORT.md) |
| **MineKey 低成本超自定义机械小键盘** | `4 层` / **`59 颗`** | `79.97 × 59.97 × 1.59` | `desktop_tilt` (`18°`) | `0.31390 mm` | **`0.0000 mm³` (PASS)** | `17 个` (`1212 KB` STEP) | `43.6 g` (`≈ ¥26.1`) | [MECHPCB_REPORT.md](./minekey-keypad/MECHPCB_REPORT.md) |
| **FocusBarTimer 桌面进度条倒计时器 V0.2** | `2 层` / **`61 颗`** | `99.97 × 24.97 × 1.60` | `desktop_tilt` (`25°`) | `0.00000 mm` | **`0.0000 mm³` (PASS)** | `10 个` (`743 KB` STEP) | `23.4 g` (`≈ ¥14.0`) | [MECHPCB_REPORT.md](./focus-bar-timer/MECHPCB_REPORT.md) |
| **Buddy 电子伙伴 ESP32-C3 便携桌面智能终端** | `2 层` / **`9 颗`** | `33.35 × 29.55 × 1.60` | `standard` | `0.34065 mm` | **`0.0000 mm³` (PASS)** | `9 个` (`619 KB` STEP) | `11.7 g` (`≈ ¥10.0`) | [MECHPCB_REPORT.md](./buddy-esp32c3/MECHPCB_REPORT.md) |

---

## 2. 分项目工程亮点与 OpenCASCADE 三维渲染图

### 2.1 `prompt-badge-4layer` —— PROMPT BADGE 四层 295 器件 32×8 LED 点阵胸牌（官方标杆板）
- **上游开源地址**：https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai (`board/rev3-4layer`)（协议：`MIT / Official EasyEDA Tutorial Reference`）
- **机电特征自动识别与建壳亮点**：4 层高密度板、295 颗物理器件、R3.3mm 圆角无安装孔（自动切换卡扣 + 32×8 LED 点阵大视窗 + 3 侧按键沉孔 + Type-C 胶壳沉台）
- **可下载产物**：[`mecad_ir.json`](./prompt-badge-4layer/mecad_ir.json) | [`enclosure_bottom.step`](./prompt-badge-4layer/mcad/enclosure_bottom.step) | [`enclosure_top.step`](./prompt-badge-4layer/mcad/enclosure_top.step) | [`enclosure_bottom_print.stl`](./prompt-badge-4layer/mcad/enclosure_bottom_print.stl) | [`enclosure_top_print.stl`](./prompt-badge-4layer/mcad/enclosure_top_print.stl)

| 整机闭合装配态 (Assembled Pose) | 上下壳爆炸配合图 (Exploded View) |
| :---: | :---: |
| ![prompt-badge-4layer Assembled](./renders/oshw04_badge_assembled.png) | ![prompt-badge-4layer Exploded](./renders/oshw04_badge_exploded.png) |

### 2.2 `minekey-keypad` —— MineKey 低成本超自定义机械小键盘
- **上游开源地址**：https://oshwhub.com/sakana68/project_nlzhgpxt（协议：`GPL-3.0`）
- **机电特征自动识别与建壳亮点**：18° 人体工学桌面倾角底座 + 11 颗凯华热插拔机械轴 14.2×14.2mm 定位开孔 + EC11 旋转编码器轴孔 + 17 个原生 `.epcb2` 3D 外壳图元回填
- **可下载产物**：[`mecad_ir.json`](./minekey-keypad/mecad_ir.json) | [`enclosure_bottom.step`](./minekey-keypad/mcad/enclosure_bottom.step) | [`enclosure_top.step`](./minekey-keypad/mcad/enclosure_top.step) | [`enclosure_bottom_print.stl`](./minekey-keypad/mcad/enclosure_bottom_print.stl) | [`enclosure_top_print.stl`](./minekey-keypad/mcad/enclosure_top_print.stl)

| 整机闭合装配态 (Assembled Pose) | 上下壳爆炸配合图 (Exploded View) |
| :---: | :---: |
| ![minekey-keypad Assembled](./renders/oshw01_minekey_assembled.png) | ![minekey-keypad Exploded](./renders/oshw01_minekey_exploded.png) |

### 2.3 `focus-bar-timer` —— FocusBarTimer 桌面进度条倒计时器 V0.2
- **上游开源地址**：https://github.com/ShixianLab/FocusBarTimer（协议：`Open Source Hardware`）
- **机电特征自动识别与建壳亮点**：25° 桌面倾角防翘曲镂空裙边壳 + 顶部 LED 进度灯条阵列视窗 + 旋转编码器开孔 + 10 个原生 `.epcb2` 3D 外壳图元回填
- **可下载产物**：[`mecad_ir.json`](./focus-bar-timer/mecad_ir.json) | [`enclosure_bottom.step`](./focus-bar-timer/mcad/enclosure_bottom.step) | [`enclosure_top.step`](./focus-bar-timer/mcad/enclosure_top.step) | [`enclosure_bottom_print.stl`](./focus-bar-timer/mcad/enclosure_bottom_print.stl) | [`enclosure_top_print.stl`](./focus-bar-timer/mcad/enclosure_top_print.stl)

| 整机闭合装配态 (Assembled Pose) | 上下壳爆炸配合图 (Exploded View) |
| :---: | :---: |
| ![focus-bar-timer Assembled](./renders/oshw02_focusbar_assembled.png) | ![focus-bar-timer Exploded](./renders/oshw02_focusbar_exploded.png) |

### 2.4 `buddy-esp32c3` —— Buddy 电子伙伴 ESP32-C3 便携桌面智能终端
- **上游开源地址**：https://github.com/ByCoCandy/buddy（协议：`Open Source Hardware`）
- **机电特征自动识别与建壳亮点**：双面贴装紧凑布局 + ESP32-C3 模组外悬包络自适应扩容 + 侧边轻触开关穿透槽 + OLED 阶梯倒角视窗
- **可下载产物**：[`mecad_ir.json`](./buddy-esp32c3/mecad_ir.json) | [`enclosure_bottom.step`](./buddy-esp32c3/mcad/enclosure_bottom.step) | [`enclosure_top.step`](./buddy-esp32c3/mcad/enclosure_top.step) | [`enclosure_bottom_print.stl`](./buddy-esp32c3/mcad/enclosure_bottom_print.stl) | [`enclosure_top_print.stl`](./buddy-esp32c3/mcad/enclosure_top_print.stl)

| 整机闭合装配态 (Assembled Pose) | 上下壳爆炸配合图 (Exploded View) |
| :---: | :---: |
| ![buddy-esp32c3 Assembled](./renders/oshw03_buddy_assembled.png) | ![buddy-esp32c3 Exploded](./renders/oshw03_buddy_exploded.png) |

