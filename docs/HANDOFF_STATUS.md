# `MechPCB Studio` 项目状态、进度与跨 Agent 接力全量手册 (`HANDOFF_STATUS.md`)

> **最后更新时间**：`2026-12-09`
> **当前版本**：`MechPCB Studio v0.4.0`（已完成 **M0 / M1 / M2 / M3 / M3.8 Top-5 战略强化**——新增 `.epro2` 中文/空格单文件无损直读、Strict `LF` + 官方 `validate.js` 100% Schema 合规 `.epcb2` 3D 外壳合成、8 类立创高频边缘连接器开孔沉台 + 纯圆 `CIRCLE` 圆筒外壳、二维 8 方向极坐标逃逸 ECO + 丝印防压焊盘跟随、**嘉立创全集团六位一体生态核价 + 1:1 定制亚克力前面板 `.DXF`/`.SVG` 导出**、**39 项全绿单测**、**10 项标准 MCP 工具**，以及 `Google v0.4.0` + `OpenAI` 实测归档）
> **设计用途**：无论你是在**同一个 AI 工具中开启新对话框**，还是**跨宿主切换 AI Agent**（Google Antigravity / Cursor Ultra / Claude Code / Codex / 豆包工作），只需阅读本文件即可在 60 秒内掌握项目的完整状态、技术架构、已验证数据、本机环境铁律与下一步精确执行动作。

---

## 一、赛事与立项核心信息（已锁定不可更改）

| 项目维度 | 官方登记/实测信息 |
| :--- | :--- |
| **赛事名称** | 《嘉立创EDA AI驱动硬件开发工具生态热身赛》（`2026.12.03 – 2027.02.12`） |
| **参赛赛道** | **AI Agent 赛道**（须接入大模型 + 多模型横向实测兼容性加分） |
| **官网已提交立项名称** | **`MechPCB板壳三维零干涉协同智能体`**（因立项表单限 20 字，仓库全称为 `MechPCB Studio`） |
| **GitHub 公开仓库** | `https://github.com/humbertcleopatr-hash/mechpcb-studio`（账号：`humbertcleopatr-hash`） |
| **README 必留话题标签** | `#嘉立创EDA AI生态热身赛` |
| **官网已登记 10 家兼容大模型厂商** | `Google`、`OpenAI`、`Anthropic`、`xAI`、`ByteDance`、`DeepSeek`、`Zhipu AI`、`Alibaba`、`Moonshot AI`、`StepFun` |
| **本地工作区结构** | 主工作区 `D:\jlc-contest`（全英文无空格路径）；正式参赛代码库 `D:\jlc-contest\03-mechpcb-studio` |

---

## 二、里程碑总体进度 (`M0` – `M4`)

- [x] **M0：赛事调研、本机 CLI 冒烟验证、赛道锁定与纯英文工作区迁移**（`2026-12-04` 完成）
  - 彻底移除旧中文路径 `D:\立创开源赛事`，规范化为 `D:\jlc-contest`。
  - 验证官方客户端 `D:/LCEDA/Professional/lceda-pro.exe` (`v4.1.105.0339a6cd`) 无头会话正常。
- [x] **M1：`MechPCB Studio v0.1.0` 初代端到端闭环原型构建**（`2026-12-04` 完成）
  - 完成热身与沙盒工程 `D:/jlc-contest/01-cli-warmup/breathing-led-555/breathing-led-555.eprj3`（`validate=0`, `lint=100/100`, 原生 `GND` 覆铜, 原生物理 `DRC=0`, 导出 20 实体 `PCB.step`）。
  - 跑通 **Case 01 (`case01_555_breathing`)**：`RMS = 0.00007 mm` 坐标对齐 → OpenCASCADE 检出 `C2` 与 `MH3` 螺柱压环干涉 `0.77551 mm³` → 反向驱动 `lceda-pro` 平移 `C2 (-1.158 mm)` 并自动绕障重布线 → 复测原生物理 `DRC = 0` 且三维干涉 `0.0000 mm³`。
- [x] **M2：GitHub 公开建仓推送 & 嘉立创官网正式提交报名立项**（`2026-12-05` 完成）
  - 建立公开仓库 `https://github.com/humbertcleopatr-hash/mechpcb-studio` 并保持连续功能级 Git Commit 历史。
  - 用户已在嘉立创立创开源硬件平台成功提交立项表单（归档见 `D:/jlc-contest/02-proposals/M2_OFFICIAL_REGISTRATION_FINAL.md`）。
- [x] **M3：`MechPCB Studio v0.2.0` 进阶能力全量实现与三大标准测试案例闭环验证**（`2026-12-05` 完成）
  - 升级支持 `rounded_rect` 圆角/多边形异形板框提取（严格对齐嘉立创 v4 `TPcbSinglePolygon` 7 元素 `["R", x, y, w, h, rot, cornerRadius]` 规范）。
  - 升级支持 3 种工业外壳拓扑：`standard`（紧凑上下壳）、`desktop_tilt`（`15°–35°` 桌面倾角仪器壳，底部自动镂空减重防翘曲裙边）、`flange_mount`（带 M4 腰型孔工业壁挂耳），以及 `screw_boss` / `snap_fit` / `hybrid` 卡扣+D型切边螺柱混合紧固。
  - 升级支持板载交互与热结构特征：**一体式 3D 打印 U 型悬臂弹性按键 (`Cantilever Button`)**、**OLED 阶梯倒角视窗**、**高发热芯片正上方对流散热百叶槽**、**Type-C `12.8×7.0 mm` 胶壳沉台与 `1.65 mm` 自由舌片插拔扫掠校验**。
  - 实现 **3 类机电装配死穴自动诊断与修复 (`diagnostics.py` + `interference_solver.py`)** 及 **违反 Z 轴物理极限的数学不等式证明安全拦截器**。
  - 实现 **双平台一键量产包导出 (`Gerber_JLCPCB.zip` + UTF-8 转码 `BOM` + `CPL` + 免支撑打印态 `STL` + 装配态 `STEP`)** 及 **嘉立创 `.epcb2` 原生 3D 外壳预览回填 (`TPcbShell` `shellType: "T&B"`)**；并在 `LCEDADriver.invoke` 内置 `--code-file` 大载荷分流机制，彻底解决 Windows 32KB 命令行长度上限 (`WinError 206`)。
  - 全部跑通并归档 **Case 01 / Case 02 / Case 03（含 3A 死穴修复与 3B 限高拦截）**，100% 覆盖官网立项书承诺的全部 4 类正常/异常验收样例！
- [x] **M3.5：`MechPCB Studio v0.3.0` 工程可靠性强化与 4 大立创开源复杂真板泛化验证**（`2026-12-08` 完成）
  - 升级 **完整嘉立创原生 `.epcb2` 3D 外壳图元合成器 (`synthesize_native_shell_records_into_epcb2`)**：自动向 `.epcb2` 写入 `TPcbShell` + `TPcbBoss`（沉头螺丝柱+十字加强筋）+ `TPcbCrease` + `TPcbShellEntity`（侧壁 Type-C 开孔沉台、轻触按键孔、OLED 视窗、凯华热插拔机械轴 `14.2×14.2mm` 轴孔、LED 点阵大窗、散热百叶、工业挂耳）。
  - 升级 **立项书 100% 对齐补丁与高密度板事务安全保障**：支持 `sch_Drc.check` (ERC) + `pcb_Drc.check` (DRC) 双重原生校验；支持限高冲突下的**自动天窗切削 / 立创现货矮封装替换 (`LOW_PROFILE_LCSC_CATALOG`)**；内置 `.epcb2` **事务级快照自动回滚 + MCAD 螺柱局部 D 型切边兜底**；新增 **嘉立创三维猴 9600 光敏树脂 / PA12 尼龙克重与参考打样费用自动核算**；在 `LCEDADriver` 内置 `v4.1.126+` 无可视宿主自动提权防节流与 `3.5 MB` 分块 STEP 流式导出。
  - 新增 **4 个立创开源硬件平台 / GitHub 真实复杂多层开源工程零干涉泛化基准集 (`examples/oshwhub_real_world_showcase/`)**：包括官方教程标杆 **4 层 295 器件 `prompt-badge-4layer` LED 胸牌**、`minekey-keypad` 4 层 59 器件 `18°` 倾角机械小键盘、`focus-bar-timer` 61 器件 `25°` 倾角定时器、`buddy-esp32c3` 双面智能终端，全部 **`0.0000 mm³` 零干涉**！
- [x] **M3.8：`MechPCB Studio v0.4.0` 五大战略强化升级（`2026-12-09` 完成）**
  - **强化 #1（`.epro2` 单文件与中文/空格路径无损直读）**：新增 `epro2_importer.py` + `mechpcb import-epro2` + MCP `mechpcb_import_epro2`，支持直接向 `pipeline`/`extract` 传入立创开源平台下载的 `.epro2`（含中文名/带空格路径），自动在纯 ASCII 沙盒无损解包并转为规范 `.eprj3`。
  - **强化 #2（Strict `LF` 行尾与官方 `validate.js` 100% Schema 合规）**：全仓新增 `.gitattributes` (`eol=lf`)，所有合成的 `PCB_SHELL` / `PCB_BOSS` / `PCB_CREASE` / `PCB_SHELL_ENTITY` 图元（`groupId: ""`, `zIndex: -1`）100% 通过官方 `easyeda-format-skill/validate.js` Ajv Schema 强校验。
  - **强化 #3（8 大类立创边缘连接器三维插拔扫掠 + 纯圆 `CIRCLE` 圆筒止口外壳）**：完整支持 `usb_c`、`micro_usb`、`usb_a`、`dc_jack`、`audio_jack`、`rj45`、`sd_card`、`terminal_block` 8 类接口开孔沉台与插拔通道校核，并支持圆形 PCB (`shape_kind="circle"`) 真 `Cylinder` 同心公母止口外壳生成。
  - **强化 #4（二维 8 方向极坐标逃逸 ECO 优化器 + 位号丝印防压焊盘跟随）**：主推挤轴受相邻 IC 阻挡时自动向正交或 `45°` 对角净空区多步长搜索逃逸，并在挪件后自动推开重叠裸铜焊盘的位号丝印。
  - **强化 #5（嘉立创全集团六位一体生态核价 + 定制亚克力前面板 `.DXF`/`.SVG`）**：自动提取立创商城 `Cxxxxxx` 编号、审计嘉立创 `≤100×100mm` 1-4层免费打样券资格、联算三维猴 3D 打印核价，并一键导出 `1:1 mm` AutoCAD `AC1009` `front_panel_acrylic.dxf` 与 `front_panel_preview.svg` 直通**嘉立创面板定制**。
- [ ] **M4：10 家大模型横向兼容性跑分归档 & 演示视频录制终审提交（进行中 · `v0.4.0` 定版就绪！）**
  - [x] **三大标准案例 + 四大真实开源复杂工程（共 7 套真板）100% 独立可克隆与六位一体交付包统一**。
  - [x] **自动化多模型评测归档引擎 (`uv run mechpcb eval-vendor`)**：自动执行全部 4 大官方验收场景、记录 SHA-256 摘要、清理临时 CAD 大文件防 Git 膨胀并自动勾选 `VENDOR_MATRIX_AND_RUNBOOK.md`。
  - [x] **OpenCASCADE 自动化回归单测与 CI 工作流模板**：`uv run pytest -v`（**39 项全绿通过**，覆盖 3 种壳体拓扑、纯圆圆筒外壳、8 类边缘连接器扫掠、`.epro2` 中文解包、官方 `validate.js` Schema、2D 8向逃逸、定制面板 DXF、标准 MCP JSON-RPC 2.0 协议、WebGL 网格导出及全部 7 套真板案例）+ [`scripts/github_actions_ci.yml`](../scripts/github_actions_ci.yml)。
  - [x] **MCP + Skill 双模架构与离线 WebGL2 交互式 3D 工作台就绪**：内置标准 `uv run mechpcb mcp` Server（**10 个精细化确定性工具**）、免安装离线 3D 爆炸/动态剖切面板 [`docs/MECHPCB_DASHBOARD.html`](./MECHPCB_DASHBOARD.html)（含 [`docs/mechpcb_3d_meshes.js`](./mechpcb_3d_meshes.js) 7 组真 B-rep 场景）、4 幕分镜脚本 [`docs/DEMO_VIDEO_SCRIPT.md`](./DEMO_VIDEO_SCRIPT.md)、可视窗口一键加载脚本 [`scripts/open_demo_in_lceda.py`](../scripts/open_demo_in_lceda.py)。
  - [ ] **待用户在 GUI 宿主中一键点选其余 8 家登记厂商**：打开 **Cursor Ultra**（跑 `Anthropic`、`xAI` 共 2 家）与 **豆包工作**（跑 `ByteDance`、`DeepSeek`、`Zhipu AI`、`Alibaba`、`Moonshot AI`、`StepFun` 共 6 家），粘贴 [`VENDOR_MATRIX_AND_RUNBOOK.md`](../examples/multi_model_eval/VENDOR_MATRIX_AND_RUNBOOK.md) 第 3 节的 4 行标准 Prompt 即可自动跑完归档！
  - [ ] **录制 3.5 分钟演示视频并官网提交**：按 [`docs/DEMO_VIDEO_SCRIPT.md`](./DEMO_VIDEO_SCRIPT.md) 录屏发布（简介保留 `#嘉立创EDA AI生态热身赛`），在活动主页提交终审。

---

## 三、代码库目录与核心模块全景图 (`D:\jlc-contest\03-mechpcb-studio`)

```text
03-mechpcb-studio/
├── .gitattributes                     # 强制全仓 .epcb2/.esch2/.eprj3/.dxf 使用 LF (\n) 行尾
├── AGENTS.md / CLAUDE.md              # 任意 AI Agent 自动加载入口规则
├── README.md                          # 赛事主中文文档（含 #嘉立创EDA AI生态热身赛 与目标验收表）
├── pyproject.toml                     # uv Python 3.12 包配置 (mechpcb-studio v0.4.0)
├── docs/
│   ├── HANDOFF_STATUS.md              # 本文件：跨会话/跨 Agent 状态与接力手册
│   ├── MECHPCB_DASHBOARD.html         # 免安装离线 WebGL2 交互式 3D 爆炸/动态剖切/穿模透视工作台
│   ├── mechpcb_3d_meshes.js           # 7 组真 OpenCASCADE B-rep 离线三维三角网格包 (44,668 tris)
│   └── DEMO_VIDEO_SCRIPT.md           # 3.5 分钟实机录屏分镜脚本
├── skills/
│   └── mechpcb-studio/SKILL.md        # 跨模型通用 Agent Skill 定义
├── src/mechpcb/
│   ├── __init__.py                    # 版本号 v0.4.0
│   ├── schema.py                      # 统一机电中间表示 MecadIR (mechpcb_ir/0.4) 数据模型
│   ├── epro2_importer.py              # .epro2 单文件与中文/空格路径无损转纯 ASCII Strict-LF .eprj3 导入器
│   ├── lceda_driver.py                # 官方原生 lceda-pro CLI 驱动器（自愈提权 + 会话销毁 + --code-file 分流）
│   ├── ecad_bridge.py                 # .eprj3/.epro2 解析、LCSC 编号/8类接口/圆板识别、ERC/DRC 与丝印跟随 ECO 引擎
│   ├── mcad_generator.py              # OpenCASCADE 参数化外壳生成器（标准/倾角/挂耳/纯圆筒、8类接口沉台、三维猴估价）
│   ├── diagnostics.py                 # 3 类机电装配死穴检测器 + Z 轴高度栈物理不可行数学证明器
│   ├── interference_solver.py         # OpenCASCADE 三维布尔求交门禁 + 二维 8 方向极坐标逃逸闭环编排器
│   ├── deliverable_packager.py        # Gerber/BOM/CPL + 1:1 定制面板 DXF/SVG + 六位一体核价 + validate.js 合规 .epcb2 合成器
│   ├── report_renderer.py             # 中文工程核验报告（含嘉立创全集团六位一体核价表）与物理拦截报告生成器
│   ├── mcp_server.py                  # 标准 MCP JSON-RPC 2.0 stdio Server (10 个精细化机电协同工具)
│   ├── webgl_exporter.py              # OpenCASCADE B-rep 实体与精确布尔碰撞体离线 WebGL 网格导出器
│   ├── eval_harness.py                # 10 大模型厂商标准化四场景实测与归档引擎
│   └── cli.py                         # 统一确定性 CLI 入口 (`uv run mechpcb ...`)
├── tests/
│   └── test_mechpcb_core.py           # 39 项无头 OpenCASCADE 几何、validate.js、.epro2、8类接口、MCP、WebGL 与 7 套真板单测
└── examples/
    ├── boards/                        # 可复现实验板生成脚本与源 .eprj3 工程
    ├── case01_555_breathing/          # 标准案例 1（正常样例 2）：螺柱三维碰撞 -> 反向推挤 C2 闭环
    ├── case02_oled_control_panel/     # 标准案例 2（正常样例 1）：R3.0圆角 + 25°桌面倾角 OLED 整机 + 双制造包 + 回填
    ├── case03_trap_diagnosis_and_guard/ # 标准案例 3（异常样例 1 & 2）：3 类死穴修复 + 6.0mm 矛盾限高数学拦截
    ├── oshwhub_real_world_showcase/   # 4 大立创开源复杂真板泛化基准集（最高 4 层 295 器件 0.0000 mm³）
    └── multi_model_eval/
        └── VENDOR_MATRIX_AND_RUNBOOK.md # 10 家模型厂商实测状态矩阵与一键复制评测 Prompt
```

---

## 四、三大标准测试案例（4 大验收场景）实测硬指标速查

| 案例编号 | 对应立项书验收场景 | 输入工程 | 核心实测指标 | 核验报告路径 |
| :--- | :--- | :--- | :--- | :--- |
| **Case 01** | **正常样例 2**：动态螺柱碰撞反向改 PCB | `01-cli-warmup/breathing-led-555` | 校准 `RMS=0.00007mm`；检出 `C2@MH3` 碰撞 `0.7755mm³` → 自动平移 `C2 (-1.158mm)` 绕障重连 → **`0.0000mm³` & `DRC=0`** | `examples/case01_555_breathing/MECHPCB_REPORT.md` |
| **Case 02** | **正常样例 1**：嵌入式交互面板 `25°` 倾角整机生成 | `examples/boards/oled-control-panel` | `R3.0mm` 圆角板 (`59.92×41.88mm`)，校准 `RMS=0.00008mm`；`25°` 倾角底座 + 2 悬臂按键 + OLED 视窗 + 散热槽；导出 `Gerber+BOM+CPL` + `.epcb2` `SHELL` 回填 (`345KB` STEP)；**`0.0000mm³` & `DRC=0`** | `examples/case02_oled_control_panel/MECHPCB_REPORT.md` |
| **Case 03A** | **异常样例 1**：多重装配死穴自动诊断与修复 | `examples/boards/trap-control-board` | 检出全部 3 项死穴（`J1` 内缩 `4.20mm` 阻挡插头 `91.46mm³`、`MH1` 贴边 `2.53mm`、`U1` `950mW` 密封积热）→ 自动推挤 `J1 (-4.054mm)` 重连 10 段铜线 + `hybrid` 卡扣 + 3 散热百叶 → **`0.0000mm³`、`pluggable=true` & `DRC=0`** | `examples/case03_trap_diagnosis_and_guard/subcase_a_traps/MECHPCB_REPORT.md` |
| **Case 03B** | **异常样例 2**：违反物理极限矛盾指令拦截 | `01-cli-warmup/breathing-led-555` (`--max-height 6.0`) | Z 栈不等式证明 `14.80mm > 6.00mm`（CNC 极限 `11.20mm`），状态 `REJECTED_PHYSICAL_IMPOSSIBILITY`，拒绝生成穿模假模型并输出 **3 套量化折中方案** | `examples/case03_trap_diagnosis_and_guard/subcase_b_height_guard/MECHPCB_REPORT.md` |

---

## 五、本机环境配置与避坑速查（新会话必读！）

1. **嘉立创客户端 CLI 路径与规则**：
   - 唯一合法路径：`D:/LCEDA/Professional/lceda-pro.exe`（实测 `v4.1.126.e878aa07`；严禁调用旧版 `C:/Program Files (x86)/...` 或第三方 `easyeda-agent`）。
   - PowerShell 捕获输出必须加管道：`(& "D:/LCEDA/Professional/lceda-pro.exe" doctor | Out-String).Trim()`；Python 内部统一通过 `mechpcb.lceda_driver.LCEDADriver` 调用。
   - **严禁关闭 `origin == "user"` 的用户编辑器窗口**！`LCEDADriver.open_session(...)` 已内置 `origin` 安全过滤与自动 `--destroy` 清理。
2. **Python 虚拟环境与 CLI 启动方式**：
   - 在 `D:\jlc-contest\03-mechpcb-studio` 目录下直接执行：
     - 环境自检：`uv run mechpcb doctor`
     - 查看全部命令：`uv run mechpcb --help` / `uv run mechpcb pipeline --help`
3. **Git 与网络代理配置**：
   - 本机代理端口为 `http://127.0.0.1:7897`。仓库 `.git/config` 已配置 `http.proxy` 与 `https.proxy`，直接 `git push origin main` 即可联通 GitHub。
   - 若在 PowerShell 中调用 `gh` CLI，先执行：`$env:HTTP_PROXY="http://127.0.0.1:7897"; $env:HTTPS_PROXY="http://127.0.0.1:7897"`。

---

## 六、接下来要做什么（M4 阶段逐步行动指南）

### 第一步：横向跑通其余 8 家 GUI 大模型厂商（`Google` 与 `OpenAI` 已完成！）
1. 确保桌面后台开着嘉立创 EDA 专业版（`uv run mechpcb doctor` 返回 `connected: true`）。
2. 打开 [`examples/multi_model_eval/VENDOR_MATRIX_AND_RUNBOOK.md`](../examples/multi_model_eval/VENDOR_MATRIX_AND_RUNBOOK.md)，复制文末第 3 节的**标准一键评测 Prompt**（内部直接调用 `uv run mechpcb eval-vendor` 自动跑满 4 场景并更新表格）：
   - 在 **Cursor Ultra** 中打开 `D:\jlc-contest\03-mechpcb-studio`，仅需切换以下 **2 家**：
     - `Anthropic`（Claude Opus 5.5 / Sonnet 5.5）
     - `xAI`（Grok 4.7）
   - 在 **豆包工作 (Doubao Work)** 中打开 `D:\jlc-contest\03-mechpcb-studio`，依次切换以下 **6 家**：
     - `ByteDance`（豆包 2.1 Pro）
     - `DeepSeek`（DeepSeek V4 Pro）
     - `Zhipu AI`（GLM 5.4）
     - `Alibaba`（Qwen 4 Max）
     - `Moonshot AI`（Kimi K3.1 Pro）
     - `StepFun`（Step 5）
3. 每跑通几家厂商，用 `git add examples/multi_model_eval/ && git commit` 提交并推送到 GitHub！

### 第二步：录制 3–5 分钟高清实机演示视频并终审交卷
1. 演示脚本建议结构（高冲击力 4 幕）：
   - **第 1 幕（痛点直击）**：展示传统 PCB 画完装不进壳（`C2` 撞螺柱、`J1` 内缩插不进 Type-C 线）。
   - **第 2 幕（25° 倾角整机一键生成 + EDA 3D 外壳同屏预览）**：演示 `Case 02` 一条命令生成圆角 `25°` 倾角外壳、悬臂按键、Gerber/BOM/CPL，并在嘉立创 EDA 专业版中打开 `eprj3_with_3d_shell` 展示带壳 3D 实时旋转预览。
   - **第 3 幕（死穴诊断 + 反向驱动嘉立创 CLI 自动改板重布线）**：演示 `Case 03A` 自动把内缩 `4.2mm` 的 Type-C 推至板边、自动重连 10 段走线过原生 DRC、开启散热百叶并达成 `0.0000 mm³` 零干涉。
   - **第 4 幕（物理极限安全拦截 + 10 大模型家族横评展示）**：演示 `Case 03B` `6.0mm` 矛盾限高被数学不等式精准拦截，最后展示 10 家国内外大模型全绿通过矩阵。
2. 视频发布简介务必保留 **`#嘉立创EDA AI生态热身赛`**，随后在活动主页提交仓库链接与视频链接完成终审交付！
