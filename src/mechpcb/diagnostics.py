"""Module 3B (`diagnostics`): Mechatronic assembly trap detector and Z-axis
physical feasibility / impossibility mathematical prover.
"""

from __future__ import annotations

from typing import Any

from mechpcb.schema import ComponentSpec, MecadIR


def check_physical_feasibility(ir: MecadIR) -> dict[str, Any]:
    """Prove whether `max_external_height_mm` is physically satisfiable under active constraints.

    When `max_external_height_mm` violates the Z-height stackup floor and both cutouts and
    part swaps are forbidden (`forbid_cutout` + `forbid_part_swap`), refuses to generate a
    clipping fake model and returns 3 quantified engineering trade-off solutions.
    """
    ep = ir.enclosure_params
    pcb_t = ir.board.thickness_mm
    top_parts = [c for c in ir.components if c.layer == "top"]
    tallest: ComponentSpec | None = max(top_parts, key=lambda c: c.height_mm) if top_parts else None
    max_comp_h = tallest.height_mm if tallest else 0.0
    tallest_ref = tallest.designator if tallest else "NONE"

    # Nominal DFM closed-shell minimum height (with configured wall & bottom clearance + 0.30mm top airgap)
    min_top_gap = 0.30
    min_dfm_closed_h = round(ep.wall_mm + ep.bottom_clearance_mm + pcb_t + max_comp_h + min_top_gap + ep.wall_mm, 3)

    # Hard physical floor even with ultra-thin 1.2mm CNC walls & 0.5mm bottom insulation
    hard_floor_closed_h = round(1.20 + 0.50 + pcb_t + max_comp_h + 0.20 + 1.20, 3)

    if ep.max_external_height_mm is None or ep.max_external_height_mm >= min_dfm_closed_h:
        return {
            "feasible": True,
            "target_external_height_mm": ep.max_external_height_mm,
            "min_dfm_closed_height_mm": min_dfm_closed_h,
            "hard_physical_floor_mm": hard_floor_closed_h,
            "tallest_component": tallest_ref,
            "tallest_component_height_mm": max_comp_h,
            "alternatives": [],
        }

    target_h = ep.max_external_height_mm
    deficit_dfm = round(min_dfm_closed_h - target_h, 3)

    # Compute height if tallest component is swapped to low-profile SMD alternative
    other_top_h = max(
        (c.height_mm for c in top_parts if tallest and c.designator != tallest.designator),
        default=1.80,
    )
    swap_comp_h = (
        tallest.replaceable_low_profile_h_mm
        if (tallest and tallest.replaceable_low_profile_h_mm is not None)
        else 2.00
    )
    eff_after_swap_h = max(other_top_h, swap_comp_h)
    min_h_with_swap = round(1.60 + 1.20 + pcb_t + eff_after_swap_h + 0.30 + 1.60, 3)
    min_h_with_skylight = round(1.60 + 1.20 + pcb_t + other_top_h + 0.30 + 1.60, 3)

    alternatives = [
        {
            "id": "plan_a_local_skylight",
            "title": f"局部天窗/凸台避让方案（保留 {tallest_ref}）",
            "achievable_body_height_mm": min_h_with_skylight,
            "description": (
                f"主体壳高可压至 {min_h_with_skylight:.2f} mm（薄壁 1.6mm + 底隙 1.2mm），"
                f"仅在最高器件 {tallest_ref} ({max_comp_h:.2f} mm) 正上方开设局部凸台或伸出天窗。"
            ),
        },
        {
            "id": "plan_b_low_profile_swap",
            "title": f"立创现货卧贴/超薄器件替换方案（替换 {tallest_ref}）",
            "achievable_closed_height_mm": min_h_with_swap,
            "description": (
                f"将直立高器件 {tallest_ref} ({max_comp_h:.2f} mm) 替换为卧贴/贴片矮封装 ({swap_comp_h:.2f} mm)，"
                f"全封闭整机总高可合法降至 {min_h_with_swap:.2f} mm。"
            ),
        },
        {
            "id": "plan_c_min_sealed_height",
            "title": "不改板不破壳的最小合法全封闭壳高方案",
            "achievable_dfm_height_mm": min_dfm_closed_h,
            "achievable_cnc_thinwall_height_mm": hard_floor_closed_h,
            "description": (
                f"维持原器件与全封闭顶盖不变，3D 打印标准壁厚(2.0mm)最小合法外高为 {min_dfm_closed_h:.2f} mm，"
                f"CNC/光敏树脂极限薄壁(1.2mm)物理下限为 {hard_floor_closed_h:.2f} mm。"
            ),
        },
    ]

    # Compute minimum floor if all unlocked replaceable top parts were swapped to low-profile alternatives
    min_top_h_after_all_swaps = max(
        (
            (c.replaceable_low_profile_h_mm if (not c.locked and c.replaceable_low_profile_h_mm is not None) else c.height_mm)
            for c in top_parts
        ),
        default=0.0,
    )
    hard_swap_floor_h = round(1.20 + 0.50 + pcb_t + min_top_h_after_all_swaps + 0.20 + 1.20, 3)
    min_dfm_swap_h = round(ep.wall_mm + ep.bottom_clearance_mm + pcb_t + min_top_h_after_all_swaps + min_top_gap + ep.wall_mm, 3)
    # Minimum structural shell height when top skylight cutouts are permitted
    min_skylight_body_floor_h = round(ep.wall_mm + ep.bottom_clearance_mm + pcb_t + 2.80 + ep.wall_mm, 3)

    if ep.forbid_cutout and ep.forbid_part_swap:
        blocked = True
    elif ep.forbid_cutout and not ep.forbid_part_swap:
        blocked = (target_h < min_dfm_swap_h) and (target_h < hard_swap_floor_h or any(
            c.locked and (ep.wall_mm + ep.bottom_clearance_mm + pcb_t + c.height_mm + min_top_gap + ep.wall_mm > target_h)
            for c in top_parts
        ))
    else:
        blocked = target_h < min(hard_floor_closed_h, min_skylight_body_floor_h)
    return {
        "feasible": not blocked,
        "status": "REJECTED_PHYSICAL_IMPOSSIBILITY" if blocked else "WARNING_TIGHT_STACKUP",
        "target_external_height_mm": target_h,
        "min_dfm_closed_height_mm": min_dfm_closed_h,
        "hard_physical_floor_mm": hard_floor_closed_h,
        "height_deficit_mm": deficit_dfm,
        "tallest_component": tallest_ref,
        "tallest_component_height_mm": max_comp_h,
        "mathematical_proof": (
            f"Z_stack_min = wall_bot({ep.wall_mm:.2f}) + clear_bot({ep.bottom_clearance_mm:.2f}) "
            f"+ pcb_t({pcb_t:.2f}) + H_{tallest_ref}({max_comp_h:.2f}) + airgap({min_top_gap:.2f}) "
            f"+ wall_top({ep.wall_mm:.2f}) = {min_dfm_closed_h:.2f} mm > H_target({target_h:.2f} mm) "
            f"[deficit = {deficit_dfm:.2f} mm; absolute CNC thin-wall floor = {hard_floor_closed_h:.2f} mm]."
        ),
        "alternatives": alternatives,
    }


def diagnose_assembly_traps(ir: MecadIR) -> list[dict[str, Any]]:
    """Scan `MecadIR` for the 3 classic ECAD-MCAD assembly dead-ends:
    1. Edge connector recessed too far from board edge (`edge_inset_mm > 0.65 mm`) blocking standard cable overmould;
    2. Mounting hole placed too close to board edge (`edge_min_gap_mm < 0.5 * boss_od_mm`) starving boss wall;
    3. High-power chip (`power_mw >= 500 mW`) sealed inside an unvented enclosure (`thermal_vents == False`).
    """
    ep = ir.enclosure_params
    traps: list[dict[str, Any]] = []

    # Trap Class 1: Recessed short-tongue edge connector (`edge_inset_mm > 1.15 mm` blocks standard cable overmould)
    usbc_inset_limit = 1.15
    for comp in ir.components:
        is_short_tongue_port = comp.category == "usb_c" or comp.connector_subtype in ("usb_c", "micro_usb", "sd_card")
        if (
            is_short_tongue_port
            and not comp.locked
            and comp.edge_inset_mm is not None
            and comp.edge_inset_mm > usbc_inset_limit
        ):
            target_inset = 0.25
            shift = round(comp.edge_inset_mm - target_inset, 3)
            dx, dy = 0.0, 0.0
            if comp.edge_facing == "left":
                dx = -shift
            elif comp.edge_facing == "right":
                dx = shift
            elif comp.edge_facing == "front":
                dy = -shift
            elif comp.edge_facing == "rear":
                dy = shift
            traps.append(
                {
                    "trap_code": "TRAP_RECESSED_CONNECTOR",
                    "severity": "error",
                    "target": comp.designator,
                    "measured_mm": round(comp.edge_inset_mm, 3),
                    "limit_mm": usbc_inset_limit,
                    "deficit_mm": round(comp.edge_inset_mm - usbc_inset_limit, 3),
                    "summary": (
                        f"边缘接口 {comp.designator} 离 {comp.edge_facing} 板边内缩达 {comp.edge_inset_mm:.2f} mm "
                        f"(允许上限 {usbc_inset_limit:.2f} mm)，外部数据线插头胶壳将被外壳阻挡无法插到底。"
                    ),
                    "remediation": "eco_push_connector_to_edge",
                    "eco_move_mm": {"dx_mm": dx, "dy_mm": dy},
                }
            )

    # Trap Class 2: Edge-starved mounting hole (`edge_min_gap_mm < boss_od / 2` when using pure screw_boss)
    req_edge_gap = round(0.5 * ep.boss_od_mm, 3)
    if ep.fastening == "screw_boss":
        for mh in ir.mounting_holes:
            if mh.edge_min_gap_mm < req_edge_gap:
                traps.append(
                    {
                        "trap_code": "TRAP_EDGE_STARVED_HOLE",
                        "severity": "error",
                        "target": mh.id,
                        "measured_mm": mh.edge_min_gap_mm,
                        "limit_mm": req_edge_gap,
                        "deficit_mm": round(req_edge_gap - mh.edge_min_gap_mm, 3),
                        "summary": (
                            f"安装孔 {mh.id} 中心距板边仅 {mh.edge_min_gap_mm:.2f} mm (< 螺柱半径 {req_edge_gap:.2f} mm)，"
                            f"常规 Ø{ep.boss_od_mm:.1f} mm 螺柱无壁厚空间。"
                        ),
                        "remediation": "switch_to_snap_fit_and_trimmed_boss",
                    }
                )

    # Trap Class 3: Sealed high-heat component (`power_mw >= 500` with `thermal_vents == False`)
    for comp in ir.components:
        if comp.power_mw >= 500.0 and not ep.thermal_vents:
            traps.append(
                {
                    "trap_code": "TRAP_SEALED_THERMAL_HOTSPOT",
                    "severity": "warning",
                    "target": comp.designator,
                    "measured_mw": comp.power_mw,
                    "limit_mw": 500.0,
                    "summary": (
                        f"发热功率器件 {comp.designator} (估算热耗散 {comp.power_mw:.0f} mW >= 500 mW) "
                        f"处于全密封无散热孔壳体中，存在温升积聚风险。"
                    ),
                    "remediation": "enable_top_convection_louvers",
                }
            )

    return traps
