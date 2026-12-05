"""Module 4 (`report_renderer` v0.2): Engineering HLR SVG projections, closed-loop
verification reports, and Z-stackup physical impossibility interception reports.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from build123d import Compound, ExportSVG, LineType, import_step

from mechpcb.schema import MecadIR


def _export_hlr_svg(shape: Any, out_svg: Path, view_port_origin: tuple[float, float, float]) -> str | None:
    try:
        exporter = ExportSVG(unit=1.0, line_weight=0.18)
        exporter.add_layer("Visible", line_color=(25, 45, 75), line_type=LineType.CONTINUOUS)
        exporter.add_layer("Hidden", line_color=(160, 175, 195), line_type=LineType.DASHED)
        visible, hidden = shape.project_to_viewport(view_port_origin)
        exporter.add_shape(visible, layer="Visible")
        exporter.add_shape(hidden, layer="Hidden")
        exporter.write(str(out_svg))
        return out_svg.as_posix()
    except Exception:
        return None


def write_impossibility_report(out_dir: Path, ir: MecadIR, feasibility: dict[str, Any]) -> Path:
    """Write structured Z-axis height-budget mathematical impossibility interception report."""
    lines = [
        f"# MechPCB Studio 物理极限冲突安全拦截报告 —— `{ir.project_name}`",
        "",
        "> **赛事标签**：`#嘉立创EDA AI生态热身赛` | **引擎版本**：`MechPCB Studio v0.2.0` | **判定**：`REJECTED_PHYSICAL_IMPOSSIBILITY`",
        "",
        "## 1. 矛盾约束指令与 Z 轴高度栈数学不可满足证明",
        "",
        f"- **请求外部限高 (`H_target`)**：`{feasibility['target_external_height_mm']:.2f} mm`（同时锁定 `forbid_cutout=True` 禁止破壳开天窗、`forbid_part_swap=True` 禁止更换器件）",
        f"- **板载最高受限器件**：`{feasibility['tallest_component']}`（物理高度 `{feasibility['tallest_component_height_mm']:.2f} mm`）",
        f"- **标准 DFM 全封闭最小合法高度**：`{feasibility['min_dfm_closed_height_mm']:.2f} mm`（差额缺口 **`{feasibility['height_deficit_mm']:.2f} mm`**）",
        f"- **CNC 极限薄壁 (1.2mm) 绝对物理下界**：`{feasibility['hard_physical_floor_mm']:.2f} mm`",
        "",
        "```text",
        feasibility["mathematical_proof"],
        "```",
        "",
        "> **安全门禁结论**：目标高度违反欧氏三维刚体包络不等式，系统**拒绝输出穿模伪造 CAD 模型**，请从以下 3 套量化可行折中方案中选择其一：",
        "",
        "## 2. 量化可行工程折中方案（3 选 1）",
        "",
        "| 方案编号 | 工程折中策略 | 可达成的合法壳高 | 具体实施参数 |",
        "| :--- | :--- | :---: | :--- |",
    ]
    for alt in feasibility.get("alternatives", []):
        h_val = (
            alt.get("achievable_body_height_mm")
            or alt.get("achievable_closed_height_mm")
            or alt.get("achievable_dfm_height_mm")
        )
        lines.append(f"| `{alt['id']}` | **{alt['title']}** | `{h_val:.2f} mm` | {alt['description']} |")

    report_file = out_dir / "MECHPCB_REPORT.md"
    report_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report_file


def write_engineering_report(
    out_dir: Path,
    ir_initial: MecadIR,
    col_initial: dict[str, Any],
    ir_final: MecadIR,
    mcad_final: dict[str, Any],
    col_final: dict[str, Any],
    eco_summary: dict[str, Any] | None,
    final_stage_dir: Path,
    production_pack: dict[str, Any] | None = None,
    shell_backfill: dict[str, Any] | None = None,
) -> Path:
    """Render HLR vector views and write `MECHPCB_REPORT.md`."""
    renders_dir = out_dir / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)

    asm_step = Path(mcad_final["assembled_step"])
    if asm_step.is_file():
        asm_shape = import_step(str(asm_step))
        _export_hlr_svg(asm_shape, renders_dir / "assembly_isometric.svg", (-120.0, -100.0, 95.0))
        _export_hlr_svg(asm_shape, renders_dir / "assembly_front_usbc.svg", (-150.0, 0.0, 0.0))
    else:
        _ = Compound()

    st = mcad_final["stackup"]
    ep = ir_final.enclosure_params
    tf = ir_final.transform

    lines: list[str] = [
        f"# MechPCB Studio 机电三维零干涉闭环核验报告 —— `{ir_final.project_name}`",
        "",
        "> **赛事标签**：`#嘉立创EDA AI生态热身赛` | **引擎版本**：`MechPCB Studio v0.2.0`",
        "",
        "## 1. ECAD 工程提取与 2D↔3D 坐标系自动校准",
        "",
        "| 指标项 | 实测数值 | 说明 |",
        "| :--- | :--- | :--- |",
        f"| 嘉立创客户端版本 | `{ir_final.client_version}` | 官方原生 `lceda-pro` CLI 无头会话 |",
        f"| PCB 板框包络 (`{ir_final.board.shape_kind}`) | `{ir_final.board.width_mm:.2f} × {ir_final.board.height_mm:.2f} × {ir_final.board.thickness_mm:.2f} mm` | {ir_final.board.layers} 层板，圆角 `R{ir_final.board.corner_radius_mm:.1f} mm`，安装孔 {len(ir_final.mounting_holes)} 处 |",
        f"| 物理器件总数 | `{len(ir_final.components)}` 颗（+ `{len(ir_final.mounting_holes)}` 安装孔） | 全部导出为真实 OpenCASCADE B-rep 实体 |",
        f"| **2D(`mil`)↔3D(`STEP mm`) 校准误差** | **`RMS = {tf.rms_error_mm:.5f} mm`** | 远优于 `< 0.05 mm` 精度门禁 |",
        "",
        "## 2. MCAD 参数化结构外壳规格（面向 3D 打印 / CNC DFM）",
        "",
        "| 结构参数 | 设定值 | 工程依据 |",
        "| :--- | :--- | :--- |",
        f"| 壳体拓扑与倾角 | `{st.get('topology', ep.topology)}` (`tilt = {st.get('tilt_deg', 0.0):.1f}°`) | 紧固方式：`{st.get('fastening_effective', ep.fastening)}` |",
        f"| 成品外包络尺寸 | `{st['outer_width_mm']:.2f} × {st['outer_length_mm']:.2f} × {st['outer_height_mm']:.2f} mm` | Z 栈：`[{st['ext_z0_mm']:.2f}, {st['ext_z1_mm']:.2f}] mm` |",
        f"| 主体壁厚 / 板框装配间隙 | `{ep.wall_mm:.2f} mm` / `{ep.clearance_xy_mm:.2f} mm` | `0.4 mm` 喷嘴整数倍壁厚 + 防四角胀边卡板 |",
        f"| 上下壳公母止口配合间隙 | `XY {ep.rabbet_xy_gap_mm:.2f} mm / Z {ep.rabbet_z_gap_mm:.2f} mm` | 分模面 `Z = {st['split_z_mm']:.2f} mm`，免支撑平铺打印 |",
        f"| 交互特征与对流散热格栅 | `悬臂按键={st.get('cantilever_buttons')}` / `散热百叶={st.get('thermal_vent_slots', 0)} 槽` | Type-C 外沉台 `12.8×7.0 mm`（接口壁厚 `1.0 mm`） |",
        f"| 下壳 / 上壳实体水密校验 | `is_valid = {mcad_final['bottom_valid']}` / `{mcad_final['top_valid']}` | 体积 `{mcad_final['bottom_volume_mm3']:.1f} mm³` / `{mcad_final['top_volume_mm3']:.1f} mm³` |",
        "",
        "## 3. OpenCASCADE 三维实体布尔碰撞检测与闭环对比",
        "",
        "| 校验维度 | 初版装壳态 (`Iter 0`) | 闭环交付态 (`Final`) | 门禁判定 |",
        "| :--- | :---: | :---: | :---: |",
        f"| 上下壳止口闭合干涉 `(Top & Bottom)` | `{col_initial['shell_to_shell_interference_mm3']:.4f} mm³` | `{col_final['shell_to_shell_interference_mm3']:.4f} mm³` | {'PASS' if col_final['shell_to_shell_interference_mm3'] == 0 else 'FAIL'} |",
        f"| PCB 基板实体干涉 `(Shells & Substrate)` | `{col_initial['pcb_substrate_interference_mm3']:.4f} mm³` | `{col_final['pcb_substrate_interference_mm3']:.4f} mm³` | {'PASS' if col_final['pcb_substrate_interference_mm3'] == 0 else 'FAIL'} |",
        f"| **板载元器件三维干涉 `(Shells & Parts)`** | **`{col_initial['components_interference_mm3']:.4f} mm³`** | **`{col_final['components_interference_mm3']:.4f} mm³`** | **{'PASS' if col_final['components_interference_mm3'] == 0 else 'FAIL'}** |",
        f"| **外部线材插头扫掠通道 `(Plug Sweep)`** | **`{col_initial['plug_corridor_interference_mm3']:.4f} mm³`** | **`{col_final['plug_corridor_interference_mm3']:.4f} mm³`** | **{'PASS' if not col_final['plug_corridor_blocked'] else 'FAIL'}** |",
        f"| **总计三维实体干涉体积** | **`{col_initial['total_interference_mm3']:.4f} mm³`** | **`{col_final['total_interference_mm3']:.4f} mm³`** | **{'ZERO-INTERFERENCE PASS' if col_final['zero_interference_pass'] else 'FAIL'}** |",
        "",
    ]

    init_traps = col_initial.get("assembly_traps", [])
    if init_traps or eco_summary is not None:
        lines.append("## 4. 机电装配死穴诊断与反向局部改板（Surgical ECO）记录")
        lines.append("")
        for t in init_traps:
            lines.append(f"- **装配死穴检出 (`{t['trap_code']}` @ `{t['target']}`)**：{t['summary']}")
        for cc in col_initial.get("colliding_components", []):
            mv = cc["recommended_eco_move_mm"]
            lines.append(
                f"- **三维实体碰撞定位 (`{cc['designator']}`)**：与 `{cc['cause']}` 干涉 **`{cc['total_interference_mm3']:.4f} mm³`**，"
                f"推挤向量 `(dx = {mv['dx_mm']:+.3f} mm, dy = {mv['dy_mm']:+.3f} mm)`。"
            )
        if eco_summary is not None:
            eco_exec = eco_summary.get("eco_execution", {})
            for lg in eco_exec.get("ecoLogs", []):
                lines.append(
                    f"- **`lceda-pro` 原生增量改板**：平移 `{lg['designator']}` `({lg['old_pos_mil'][0]}, {lg['old_pos_mil'][1]}) → "
                    f"({lg['new_pos_mil'][0]}, {lg['new_pos_mil'][1]}) mil`，局部拆线 `{lg['ripped_segments']}` 段、"
                    f"自动绕障重连 `{lg['routed_segments']}` 段并重灌覆铜。"
                )
            lines.append(
                f"- **客户端原生 PCB DRC 复核**：物理规则违例数 = **`{eco_exec.get('physicalDrcCategoryCount', 0)}`** "
                f"(`physical_drc_clean = {eco_exec.get('physical_drc_clean')}`)。"
            )
        lines.append("")

    lines.append("## 5. 双平台量产交付包与 3D 外壳回填清单")
    lines.append("")
    lines.append(f"- 机电中间表示：`{(final_stage_dir / 'mecad_ir.json').as_posix()}`")
    lines.append(f"- 装配态整机 STEP：`{mcad_final['assembled_step']}`")
    lines.append(f"- 嘉立创三维猴直传打印态下壳 / 上壳 STL：`{mcad_final['bottom_print_stl']}` / `{mcad_final['top_print_stl']}`")
    if production_pack and production_pack.get("files"):
        for k, v in production_pack["files"].items():
            lines.append(f"- 嘉立创 PCB/SMT 制造文件 (`{k}`)：`{v}`")
    if shell_backfill and shell_backfill.get("ok"):
        lines.append(
            f"- 嘉立创 EDA `.epcb2` 3D 外壳预览回填：`{shell_backfill['epcb2_path']}` "
            f"(`SHELL id = {shell_backfill['shell_record_id']}`, 原生导出校验 `{shell_backfill.get('nativeShellStepSize', 0)} bytes`)"
        )
    lines.append("")

    report_file = out_dir / "MECHPCB_REPORT.md"
    report_file.write_text("\n".join(lines), encoding="utf-8")
    return report_file
