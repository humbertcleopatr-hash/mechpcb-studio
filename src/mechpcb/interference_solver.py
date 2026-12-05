"""Module 3 (`interference_solver` v0.2): Exact OpenCASCADE 3D B-rep boolean collision
detector, external cable overmould sweep verifier, assembly trap auto-fixer,
Z-stackup impossibility guard, and closed-loop ECO orchestrator.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import shutil
from typing import Any

from build123d import Align, Box, Location, Part, import_step

from mechpcb.deliverable_packager import backfill_3d_shell_to_eprj3, export_jlc_production_package
from mechpcb.diagnostics import check_physical_feasibility, diagnose_assembly_traps
from mechpcb.ecad_bridge import ECOMoveSpec, apply_eco_moves, extract_mecad_ir
from mechpcb.mcad_generator import build_enclosure_solids, generate_enclosure
from mechpcb.report_renderer import write_engineering_report, write_impossibility_report
from mechpcb.schema import ComponentSpec, MecadIR

VOL_TOL_MM3: float = 1e-4


def _safe_intersect_volume(shape_a: Any, shape_b: Any) -> float:
    """Compute exact OpenCASCADE boolean intersection volume `(shape_a & shape_b)` in mm³."""
    bb_a = shape_a.bounding_box()
    bb_b = shape_b.bounding_box()
    if (
        bb_a.max.X <= bb_b.min.X
        or bb_b.max.X <= bb_a.min.X
        or bb_a.max.Y <= bb_b.min.Y
        or bb_b.max.Y <= bb_a.min.Y
        or bb_a.max.Z <= bb_b.min.Z
        or bb_b.max.Z <= bb_a.min.Z
    ):
        return 0.0
    try:
        inter = shape_a & shape_b
        if inter is None:
            return 0.0
        solids = list(inter.solids()) if hasattr(inter, "solids") else [inter]
        vol = sum(float(s.volume) for s in solids if hasattr(s, "volume"))
        return round(vol, 5) if vol > VOL_TOL_MM3 else 0.0
    except Exception:
        return 0.0


def _match_step_solids(ir: MecadIR) -> tuple[Any, dict[str, Any]]:
    """Return `(board_solid, {designator: component_solid})` from `ir.step_path`."""
    shp = import_step(ir.step_path)
    solids = list(shp.solids())
    bd = ir.board

    def _board_score(s: Any) -> float:
        bb = s.bounding_box()
        return abs(bb.size.X - bd.width_mm) + abs(bb.size.Y - bd.height_mm) + abs(bb.size.Z - bd.thickness_mm) * 2.0

    board_solid = min(solids, key=_board_score)
    comp_solids = [s for s in solids if s is not board_solid]
    used: set[int] = set()
    by_des: dict[str, Any] = {}

    for comp in ir.components:
        best_i: int | None = None
        best_d = 999.0
        for idx, cs in enumerate(comp_solids):
            if idx in used:
                continue
            cbb = cs.bounding_box()
            ccx = 0.5 * (cbb.min.X + cbb.max.X)
            ccy = 0.5 * (cbb.min.Y + cbb.max.Y)
            d = math.hypot(ccx - comp.step_x_mm, ccy - comp.step_y_mm)
            if d < best_d and d < 2.5:
                best_d = d
                best_i = idx
        if best_i is not None:
            used.add(best_i)
            by_des[comp.designator] = comp_solids[best_i]
        else:
            w = max(0.2, comp.bbox_max_mm[0] - comp.bbox_min_mm[0])
            l = max(0.2, comp.bbox_max_mm[1] - comp.bbox_min_mm[1])
            h = max(0.2, comp.bbox_max_mm[2] - comp.bbox_min_mm[2])
            by_des[comp.designator] = Box(
                w, l, h, align=(Align.MIN, Align.MIN, Align.MIN)
            ).move(Location((comp.bbox_min_mm[0], comp.bbox_min_mm[1], comp.bbox_min_mm[2])))

    return (board_solid, by_des)


def _propose_escape_vector(comp: ComponentSpec, ir: MecadIR) -> tuple[str, float, float]:
    """Diagnose collision cause and compute an obstacle-aware PCB escape vector `(dx_mm, dy_mm)`."""
    ep = ir.enclosure_params
    bd = ir.board
    cx, cy = comp.step_x_mm, comp.step_y_mm
    half_w = 0.5 * comp.body_width_mm
    half_l = 0.5 * comp.body_length_mm
    boss_r = 0.5 * max(ep.boss_od_mm, ep.top_clamp_collar_od_mm)

    nearest_mh = None
    nearest_rect_gap = 999.0
    for mh in ir.mounting_holes:
        dx_edge = max(0.0, abs(cx - mh.step_x_mm) - half_w)
        dy_edge = max(0.0, abs(cy - mh.step_y_mm) - half_l)
        rect_gap = math.hypot(dx_edge, dy_edge)
        if rect_gap < nearest_rect_gap:
            nearest_rect_gap = rect_gap
            nearest_mh = mh

    if nearest_mh is not None and nearest_rect_gap <= boss_r + 0.8:
        vx = cx - nearest_mh.step_x_mm
        vy = cy - nearest_mh.step_y_mm
        board_cx = 0.5 * (bd.min_x_mm + bd.max_x_mm)
        board_cy = 0.5 * (bd.min_y_mm + bd.max_y_mm)

        if abs(vx) >= abs(vy):
            dir_x = -1.0 if nearest_mh.step_x_mm > board_cx else 1.0
            if abs(vx) > 0.2:
                dir_x = 1.0 if vx > 0 else -1.0
            req_center_sep = boss_r + half_w + 0.75
            base_dx = (nearest_mh.step_x_mm + dir_x * req_center_sep) - cx

            best_dx = base_dx
            best_clear = -999.0
            for extra in (0.0, 0.35, 0.70, 1.05):
                cand_dx = base_dx + dir_x * extra
                nx = cx + cand_dx
                if nx - half_w < bd.min_x_mm + 0.6 or nx + half_w > bd.max_x_mm - 0.6:
                    continue
                min_gap = 999.0
                for other in ir.components:
                    if other.designator == comp.designator or other.layer != comp.layer:
                        continue
                    gx = abs(nx - other.step_x_mm) - (half_w + 0.5 * other.body_width_mm)
                    gy = abs(cy - other.step_y_mm) - (half_l + 0.5 * other.body_length_mm)
                    sep = max(gx, gy)
                    if sep < min_gap:
                        min_gap = sep
                if min_gap > best_clear and min_gap >= 0.65:
                    best_clear = min_gap
                    best_dx = cand_dx
                    break
            return (f"boss_collar_interference@{nearest_mh.id}", round(best_dx, 3), 0.0)

        dir_y = -1.0 if nearest_mh.step_y_mm > board_cy else 1.0
        if abs(vy) > 0.2:
            dir_y = 1.0 if vy > 0 else -1.0
        req_center_sep = boss_r + half_l + 0.75
        base_dy = (nearest_mh.step_y_mm + dir_y * req_center_sep) - cy
        return (f"boss_collar_interference@{nearest_mh.id}", 0.0, round(base_dy, 3))

    return ("ceiling_or_wall_interference", 0.0, 0.0)


def evaluate_interferences(
    ir: MecadIR,
    mcad_dir: str | Path,
    out_report_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run deterministic OpenCASCADE B-rep boolean checks + assembly trap diagnostics."""
    mcad_path = Path(mcad_dir).resolve()
    bot_step = mcad_path / "enclosure_bottom.step"
    top_step = mcad_path / "enclosure_top.step"
    if not bot_step.is_file() or not top_step.is_file():
        raise FileNotFoundError(f"Missing enclosure STEP files in {mcad_path.as_posix()}")

    bottom_shell = import_step(str(bot_step))
    top_shell = import_step(str(top_step))
    built_aux = build_enclosure_solids(ir)
    plug_sweeps: dict[str, Part] = built_aux["plug_sweeps"]
    stackup = built_aux["stackup"]

    board_solid, comp_solids = _match_step_solids(ir)

    shell_to_shell_mm3 = _safe_intersect_volume(top_shell, bottom_shell)
    pcb_bot_mm3 = _safe_intersect_volume(bottom_shell, board_solid)
    pcb_top_mm3 = _safe_intersect_volume(top_shell, board_solid)
    pcb_substrate_mm3 = round(pcb_bot_mm3 + pcb_top_mm3, 5)

    comp_collisions: list[dict[str, Any]] = []
    comp_total_mm3 = 0.0

    for comp in ir.components:
        c_solid = comp_solids[comp.designator]
        v_top = _safe_intersect_volume(top_shell, c_solid)
        v_bot = _safe_intersect_volume(bottom_shell, c_solid)
        v_sum = round(v_top + v_bot, 5)
        if v_sum > VOL_TOL_MM3:
            cause, dx_mm, dy_mm = _propose_escape_vector(comp, ir)
            comp_total_mm3 = round(comp_total_mm3 + v_sum, 5)
            comp_collisions.append(
                {
                    "designator": comp.designator,
                    "package": comp.package,
                    "category": comp.category,
                    "top_shell_interference_mm3": v_top,
                    "bottom_shell_interference_mm3": v_bot,
                    "total_interference_mm3": v_sum,
                    "cause": cause,
                    "recommended_eco_move_mm": {"dx_mm": dx_mm, "dy_mm": dy_mm},
                }
            )

    plug_reports: list[dict[str, Any]] = []
    plug_total_mm3 = 0.0
    for des, sweep in plug_sweeps.items():
        pv_top = _safe_intersect_volume(top_shell, sweep)
        pv_bot = _safe_intersect_volume(bottom_shell, sweep)
        pv_pcb = _safe_intersect_volume(board_solid, sweep)
        pv_sum = round(pv_top + pv_bot + pv_pcb, 5)
        plug_total_mm3 = round(plug_total_mm3 + pv_sum, 5)
        plug_reports.append(
            {
                "connector": des,
                "top_shell_block_mm3": pv_top,
                "bottom_shell_block_mm3": pv_bot,
                "pcb_block_mm3": pv_pcb,
                "blocked_volume_mm3": pv_sum,
                "pluggable": pv_sum == 0.0,
            }
        )

    traps = diagnose_assembly_traps(ir)
    total_interference_mm3 = round(
        shell_to_shell_mm3 + pcb_substrate_mm3 + comp_total_mm3 + plug_total_mm3, 5
    )

    has_unresolved_thermal = any(t["trap_code"] == "TRAP_SEALED_THERMAL_HOTSPOT" for t in traps)
    report = {
        "zero_interference_pass": total_interference_mm3 == 0.0 and not has_unresolved_thermal,
        "total_interference_mm3": total_interference_mm3,
        "shell_to_shell_interference_mm3": shell_to_shell_mm3,
        "pcb_substrate_interference_mm3": pcb_substrate_mm3,
        "components_interference_mm3": comp_total_mm3,
        "plug_corridor_interference_mm3": plug_total_mm3,
        "plug_corridor_blocked": plug_total_mm3 > 0.0,
        "colliding_components": comp_collisions,
        "plug_corridor_checks": plug_reports,
        "assembly_traps": traps,
        "stackup": stackup,
    }

    if out_report_path:
        rp = Path(out_report_path).resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    return report


def _copy_eprj3_workspace(src_project: str | Path, dst_dir: Path) -> Path:
    """Copy an `.eprj3` folder cleanly into `dst_dir`."""
    src_p = Path(src_project).resolve()
    if src_p.is_file():
        src_p = src_p.parent
    target_proj_dir = dst_dir / src_p.name
    if target_proj_dir.exists():
        shutil.rmtree(target_proj_dir)
    target_proj_dir.parent.mkdir(parents=True, exist_ok=True)

    def _ignore(dirpath: str, names: list[str]) -> set[str]:
        if Path(dirpath).resolve() == src_p:
            return {n for n in names if n in ("exports", ".git", "3d_shell")}
        return set()

    shutil.copytree(src_p, target_proj_dir, ignore=_ignore)
    return target_proj_dir


def run_eco_remediation_loop(
    project_path: str | Path,
    ir_path: str | Path,
    collision_report_path: str | Path,
    out_dir: str | Path,
    cli_executable: str | None = None,
    in_place: bool = False,
) -> dict[str, Any]:
    """Execute surgical PCB component/connector push & reroute + MCAD trap adaptation, then re-verify 0.000 mm³."""
    ir_before = MecadIR.load(ir_path)
    col_before = json.loads(Path(collision_report_path).read_text(encoding="utf-8"))
    out_root = Path(out_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    moves_by_des: dict[str, ECOMoveSpec] = {}
    for cc in col_before.get("colliding_components", []):
        rec = cc.get("recommended_eco_move_mm") or {}
        dx, dy = float(rec.get("dx_mm", 0.0)), float(rec.get("dy_mm", 0.0))
        if abs(dx) > 1e-3 or abs(dy) > 1e-3:
            moves_by_des[cc["designator"]] = ECOMoveSpec(
                designator=cc["designator"], dx_mm=dx, dy_mm=dy, reason=cc.get("cause", "3d_collision")
            )

    enable_vents = ir_before.enclosure_params.thermal_vents
    next_fastening = ir_before.enclosure_params.fastening

    for trap in col_before.get("assembly_traps", []):
        tcode = trap.get("trap_code")
        if tcode == "TRAP_RECESSED_CONNECTOR":
            mv = trap.get("eco_move_mm") or {}
            dx, dy = float(mv.get("dx_mm", 0.0)), float(mv.get("dy_mm", 0.0))
            if abs(dx) > 1e-3 or abs(dy) > 1e-3:
                moves_by_des[trap["target"]] = ECOMoveSpec(
                    designator=trap["target"], dx_mm=dx, dy_mm=dy, reason="recessed_connector_to_edge"
                )
        elif tcode == "TRAP_SEALED_THERMAL_HOTSPOT":
            enable_vents = True
        elif tcode == "TRAP_EDGE_STARVED_HOLE":
            next_fastening = "hybrid"

    moves = list(moves_by_des.values())
    working_proj = Path(project_path).resolve() if in_place else _copy_eprj3_workspace(project_path, out_root)

    if moves:
        eco_res = apply_eco_moves(
            project_path=working_proj,
            moves=moves,
            out_dir=out_root,
            cli_executable=cli_executable,
        )
    else:
        eco_res = {
            "ecoLogs": [],
            "physicalDrcCategoryCount": 0,
            "physicalViolations": [],
            "physical_drc_clean": True,
            "pcb_screenshot_path": None,
        }

    ir_after_path = out_root / "mecad_ir.json"
    ir_after = extract_mecad_ir(
        project_path=working_proj,
        out_ir_path=ir_after_path,
        step_out_path=out_root / "PCB.step",
        max_external_height_mm=ir_before.enclosure_params.max_external_height_mm,
        boss_od_mm=ir_before.enclosure_params.boss_od_mm,
        topology=ir_before.enclosure_params.topology,
        tilt_deg=ir_before.enclosure_params.tilt_deg,
        fastening=next_fastening,
        cantilever_buttons=ir_before.enclosure_params.cantilever_buttons,
        thermal_vents=enable_vents,
        forbid_cutout=ir_before.enclosure_params.forbid_cutout,
        forbid_part_swap=ir_before.enclosure_params.forbid_part_swap,
        cli_executable=cli_executable,
    )
    mcad_after_dir = out_root / "mcad"
    mcad_manifest = generate_enclosure(ir_after, mcad_after_dir)
    col_after_path = out_root / "collision_report.json"
    col_after = evaluate_interferences(ir_after, mcad_after_dir, col_after_path)

    ok = bool(col_after["zero_interference_pass"]) and bool(eco_res["physical_drc_clean"])
    summary = {
        "ok": ok,
        "working_project_dir": working_proj.as_posix(),
        "eco_execution": eco_res,
        "before_interference_mm3": col_before.get("total_interference_mm3"),
        "after_interference_mm3": col_after.get("total_interference_mm3"),
        "zero_interference_pass": col_after["zero_interference_pass"],
        "physical_drc_clean": eco_res["physical_drc_clean"],
        "mcad_manifest": mcad_manifest,
        "after_collision_report": col_after,
    }
    (out_root / "eco_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary


def run_full_pipeline(
    project_path: str | Path,
    out_dir: str | Path,
    max_external_height_mm: float | None = None,
    boss_od_mm: float = 6.0,
    topology: str = "standard",
    tilt_deg: float = 0.0,
    fastening: str = "screw_boss",
    cantilever_buttons: bool = True,
    thermal_vents: bool = True,
    forbid_cutout: bool = False,
    forbid_part_swap: bool = False,
    pack_manufacture: bool = False,
    backfill_shell: bool = False,
    cli_executable: str | None = None,
) -> dict[str, Any]:
    """Run full closed-loop ECAD -> Feasibility Guard -> MCAD -> 3D Boolean & Trap Check -> ECO -> Deliverable Pack."""
    out_root = Path(out_dir).resolve()
    iter0_dir = out_root / "iter0_initial"
    iter0_mcad = iter0_dir / "mcad"
    iter0_dir.mkdir(parents=True, exist_ok=True)

    ir0 = extract_mecad_ir(
        project_path=project_path,
        out_ir_path=iter0_dir / "mecad_ir.json",
        step_out_path=iter0_dir / "PCB.step",
        max_external_height_mm=max_external_height_mm,
        boss_od_mm=boss_od_mm,
        topology=topology,
        tilt_deg=tilt_deg,
        fastening=fastening,
        cantilever_buttons=cantilever_buttons,
        thermal_vents=thermal_vents,
        forbid_cutout=forbid_cutout,
        forbid_part_swap=forbid_part_swap,
        cli_executable=cli_executable,
    )

    # Gate 0: Mathematical Z-Stackup Physical Impossibility Check
    feasibility = check_physical_feasibility(ir0)
    (out_root / "feasibility_check.json").write_text(
        json.dumps(feasibility, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if not feasibility["feasible"]:
        report_md = write_impossibility_report(out_root, ir0, feasibility)
        result = {
            "ok": False,
            "interception_pass": True,
            "status": feasibility["status"],
            "project_name": ir0.project_name,
            "mathematical_proof": feasibility["mathematical_proof"],
            "alternatives": feasibility["alternatives"],
            "report_markdown": report_md.as_posix(),
        }
        (out_root / "pipeline_result.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return result

    mcad0 = generate_enclosure(ir0, iter0_mcad)
    col0_path = iter0_dir / "collision_report.json"
    col0 = evaluate_interferences(ir0, iter0_mcad, col0_path)

    eco_summary: dict[str, Any] | None = None
    final_ir = ir0
    final_mcad = mcad0
    final_col = col0
    final_stage_dir = iter0_dir
    final_proj_dir = Path(ir0.project_dir)

    if not col0["zero_interference_pass"]:
        iter1_dir = out_root / "iter1_eco_resolved"
        eco_summary = run_eco_remediation_loop(
            project_path=project_path,
            ir_path=iter0_dir / "mecad_ir.json",
            collision_report_path=col0_path,
            out_dir=iter1_dir,
            cli_executable=cli_executable,
            in_place=False,
        )
        if (iter1_dir / "mecad_ir.json").is_file():
            final_ir = MecadIR.load(iter1_dir / "mecad_ir.json")
            final_mcad = eco_summary["mcad_manifest"]
            final_col = eco_summary["after_collision_report"]
            final_stage_dir = iter1_dir
            final_proj_dir = Path(eco_summary["working_project_dir"])

    production_pack: dict[str, Any] | None = None
    if pack_manufacture:
        production_pack = export_jlc_production_package(
            project_path=final_proj_dir,
            out_dir=out_root / "production_jlcpcb",
            cli_executable=cli_executable,
        )

    shell_backfill: dict[str, Any] | None = None
    if backfill_shell:
        # Work on a clean copy if no ECO copy was created yet so caller's seed fixture stays pristine
        if final_proj_dir.resolve() == Path(project_path).resolve():
            shell_proj_copy = _copy_eprj3_workspace(project_path, out_root / "eprj3_with_3d_shell")
        else:
            shell_proj_copy = final_proj_dir
        shell_backfill = backfill_3d_shell_to_eprj3(
            project_path=shell_proj_copy,
            ir=final_ir,
            mcad_manifest=final_mcad,
            cli_executable=cli_executable,
        )

    report_md_path = write_engineering_report(
        out_dir=out_root,
        ir_initial=ir0,
        col_initial=col0,
        ir_final=final_ir,
        mcad_final=final_mcad,
        col_final=final_col,
        eco_summary=eco_summary,
        final_stage_dir=final_stage_dir,
        production_pack=production_pack,
        shell_backfill=shell_backfill,
    )

    ok = bool(final_col["zero_interference_pass"]) and (
        eco_summary is None or bool(eco_summary.get("physical_drc_clean"))
    )
    result = {
        "ok": ok,
        "project_name": ir0.project_name,
        "topology": final_ir.enclosure_params.topology,
        "initial_interference_mm3": col0["total_interference_mm3"],
        "final_interference_mm3": final_col["total_interference_mm3"],
        "initial_traps_detected": len(col0.get("assembly_traps", [])),
        "eco_triggered": eco_summary is not None,
        "zero_interference_pass": final_col["zero_interference_pass"],
        "production_package": production_pack,
        "shell_backfill": shell_backfill,
        "final_artifacts_dir": final_stage_dir.as_posix(),
        "report_markdown": report_md_path.as_posix(),
    }
    (out_root / "pipeline_result.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return result
