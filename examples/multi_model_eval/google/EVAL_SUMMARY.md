# 大模型横向兼容性实测归档 —— `Google` (✅ ALL 4 SCENARIOS PASSED)

> **赛事标签**：`#嘉立创EDA AI生态热身赛` | **作品版本**：`MechPCB Studio v0.4.0`

## 1. 测试环境与模型版本元数据

| 字段 | 实测记录 |
| :--- | :--- |
| **大模型厂商 (Vendor)** | `Google` |
| **模型名称及版本 (Model)** | `Gemini (Google AI Ultra)` |
| **Agent 宿主环境 (Host)** | `Google Antigravity` |
| **实测时间戳 (ISO-8601)** | `2026-12-09T11:05:30+08:00` |
| **嘉立创 EDA 客户端版本** | `4.1.126.e878aa07` (原生 `lceda-pro` CLI) |
| **MCP JSON-RPC 2.0 协议核验** | `PASS` (`10` 个机电协同 Tool) |
| **全套实测总耗时** | `255.94 s` |
| **综合核验结论** | **`4 / 4 PASS`** |

## 2. 四大官方验收样例逐项运行记录

| 场景 ID | 对应立项验收样例 | 核心实测结果 | 耗时 | 判定 |
| :--- | :--- | :--- | :---: | :---: |
| `case01_555_breathing` | 正常样例 2（动态螺柱三维碰撞 -> 反向推挤改板重布线） | `0.77551 -> 0.0 mm³`, STEP SHA `d9e4f178e7f4d478` | `77.26s` | ✅ PASS |
| `case02_oled_control_panel` | 正常样例 1（圆角 OLED 控制板 25° 桌面倾角外壳 + 双制造包 + 3D外壳回填） | 干涉 `0.0 mm³`, Gerber SHA `04cd5935f1082bb2`, 原生外壳 `16` 图元 (`653039 B`) | `74.54s` | ✅ PASS |
| `case03a_trap_remediation` | 异常样例 1（3 类机电装配死穴全检出 + 自动推挤 J1 至板边与百叶窗修复） | 检出 `3` 死穴, `88.83352 -> 0.0 mm³` | `75.02s` | ✅ PASS |
| `case03b_height_impossibility_guard` | 异常样例 2（违反 Z 轴物理极限的矛盾指令安全拦截 + 3 套折中方案） | `REJECTED_PHYSICAL_IMPOSSIBILITY` + `3` 套折中方案 | `21.62s` | ✅ PASS |

## 3. 可复现运行命令与预期对照

- **`case01_555_breathing`**
  - 运行命令：`uv run mechpcb pipeline --project "D:/jlc-contest/03-mechpcb-studio/examples/boards/breathing-led-555" --out-dir "<eval_dir>/case01"`
  - 预期结果：检出 C2 螺柱压环碰撞 (>0 mm³) -> 自动 ECO 推挤重连 -> 原生 DRC=0 & 最终干涉=0.0000 mm³
- **`case02_oled_control_panel`**
  - 运行命令：`uv run mechpcb pipeline --project "D:/jlc-contest/03-mechpcb-studio/examples/boards/oled-control-panel" --out-dir "<eval_dir>/case02" --topology desktop_tilt --tilt-deg 25 --pack-manufacture --backfill-shell`
  - 预期结果：25° 倾角底座 + 悬臂按键 + OLED 视窗；干涉=0.0000 mm³；导出 Gerber/BOM/CPL；.epcb2 SHELL 回填成功
- **`case03a_trap_remediation`**
  - 运行命令：`uv run mechpcb pipeline --project "D:/jlc-contest/03-mechpcb-studio/examples/boards/trap-control-board" --out-dir "<eval_dir>/case03a" --no-thermal-vents`
  - 预期结果：检出全部 3 类死穴 + 91.46mm³ 插头阻挡 -> 自动推 J1 至板边重连 + hybrid 卡扣 + 散热格栅 -> 0.0000 mm³ & DRC=0
- **`case03b_height_impossibility_guard`**
  - 运行命令：`uv run mechpcb pipeline --project "D:/jlc-contest/03-mechpcb-studio/examples/boards/breathing-led-555" --out-dir "<eval_dir>/case03b" --max-height 6.0 --forbid-cutout --forbid-part-swap`
  - 预期结果：输出 Z 栈不等式数学证明，状态 REJECTED_PHYSICAL_IMPOSSIBILITY，拒绝输出穿模 CAD 并给出 3 套量化折中方案
