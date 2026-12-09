"""Module 2 (`mcad_generator` v0.2): Parametric DFM-compliant 3D PCB enclosure engine
powered by `build123d` (OpenCASCADE B-rep kernel).

Capabilities in v0.2:
- Conformal outline support: Rectangular, Rounded-Rectangular, and Arbitrary Polygon PCBs;
- Three shell topologies: `standard`, `desktop_tilt` (15°–35° ergonomic wedge pedestal), and `flange_mount` (wall/DIN ears);
- Fastening modes: M2/M2.5/M3 heat-set insert bosses + top clamping posts, perimeter snap-fit clips, or hybrid;
- USB Type-C `9.6 x 3.8 mm` tongue opening + `12.8 x 7.0 mm` outer cable overmould recess (wall <= 1.0 mm);
- Integrated 3D-printed U-slot compliant cantilever buttons with raised finger cap & internal plunger;
- Stepped viewing bezel window for OLED/LCD displays;
- Automatic top thermal convection louver grille above high-power dissipation ICs (`power_mw >= 500`).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from build123d import (
    Align,
    Axis,
    Box,
    BuildPart,
    BuildSketch,
    Compound,
    Cylinder,
    Kind,
    Location,
    Locations,
    Part,
    Plane,
    Polygon,
    Rectangle,
    RectangleRounded,
    SlotOverall,
    chamfer,
    export_step,
    export_stl,
    extrude,
    import_step,
    offset,
)

from mechpcb.schema import BoardOutlineSpec, ComponentSpec, MecadIR


# Standardized 3D opening + external plug overmould recess + free tongue specs (mm) across 8 JLC connector families
CONNECTOR_CUTOUT_PROFILES: dict[str, dict[str, float]] = {
    "usb_c":          {"open_w": 9.6,  "open_h": 3.8,  "rec_w": 12.8, "rec_h": 7.0,  "port_wall": 1.0, "free_tongue": 1.65, "corner_r": 1.5},
    "micro_usb":      {"open_w": 8.4,  "open_h": 3.4,  "rec_w": 11.4, "rec_h": 6.4,  "port_wall": 1.0, "free_tongue": 1.50, "corner_r": 1.2},
    "usb_a":          {"open_w": 14.4, "open_h": 7.0,  "rec_w": 17.2, "rec_h": 9.6,  "port_wall": 1.2, "free_tongue": 2.00, "corner_r": 0.8},
    "dc_jack":        {"open_w": 9.4,  "open_h": 11.0, "rec_w": 12.0, "rec_h": 12.6, "port_wall": 1.2, "free_tongue": 2.20, "corner_r": 2.0},
    "audio_jack":     {"open_w": 6.4,  "open_h": 6.4,  "rec_w": 9.6,  "rec_h": 9.6,  "port_wall": 1.1, "free_tongue": 1.80, "corner_r": 2.8},
    "rj45":           {"open_w": 16.4, "open_h": 13.8, "rec_w": 18.6, "rec_h": 15.8, "port_wall": 1.4, "free_tongue": 2.50, "corner_r": 0.8},
    "sd_card":        {"open_w": 12.6, "open_h": 2.4,  "rec_w": 15.2, "rec_h": 5.2,  "port_wall": 1.0, "free_tongue": 1.40, "corner_r": 0.6},
    "terminal_block": {"open_w": 8.0,  "open_h": 6.5,  "rec_w": 10.0, "rec_h": 8.2,  "port_wall": 1.4, "free_tongue": 2.50, "corner_r": 0.8},
}


def resolve_edge_connector_profile(comp: ComponentSpec, ep_params: Any = None) -> dict[str, float] | None:
    """Return 3D cutout & overmould recess profile dict if `comp` is a supported board-edge port."""
    sub = (comp.connector_subtype or "").strip().lower()
    if comp.category == "usb_c":
        sub = "usb_c"
    elif comp.category == "connector" and comp.edge_facing is not None and not sub:
        # Infer from package/value even on legacy IR JSONs without explicit connector_subtype
        text = f"{comp.designator} {comp.package} {comp.value}".upper()
        for key, tokens in (
            ("micro_usb", ("MICRO-USB", "MICRO_USB", "USB-MICRO")),
            ("usb_a", ("USB-A", "USB_A", "USBA")),
            ("dc_jack", ("DC-005", "DC005", "BARREL", "DC_JACK")),
            ("audio_jack", ("PJ-320", "PJ320", "AUDIO", "3.5MM")),
            ("rj45", ("RJ45", "8P8C", "HR911105", "ETHERNET")),
            ("sd_card", ("MICROSD", "TF-", "TF_", "SD-CARD")),
            ("terminal_block", ("KF301", "KF128", "XH2.54", "PH2.0", "TERMINAL", "JST")),
        ):
            if any(tk in text for tk in tokens):
                sub = key
                break
    if not sub or sub not in CONNECTOR_CUTOUT_PROFILES:
        return None
    prof = dict(CONNECTOR_CUTOUT_PROFILES[sub])
    if sub == "usb_c" and ep_params is not None:
        prof["open_w"] = float(ep_params.usbc_opening_w_mm)
        prof["open_h"] = float(ep_params.usbc_opening_h_mm)
        prof["rec_w"] = float(ep_params.usbc_recess_w_mm)
        prof["rec_h"] = float(ep_params.usbc_recess_h_mm)
        prof["port_wall"] = float(ep_params.usbc_port_wall_max_mm)
    return prof


def estimate_sanweihou_print_cost(bottom_volume_mm3: float, top_volume_mm3: float) -> dict[str, float]:
    """Estimate JLCPCB Sanweihou (嘉立创三维猴) 3D printing mass (g) and reference prototyping cost (CNY)."""
    total_cm3 = max(0.0, (float(bottom_volume_mm3) + float(top_volume_mm3)) / 1000.0)
    sla_resin_g = round(total_cm3 * 1.18, 2)    # 9600 photosensitive resin (1.18 g/cm³)
    sls_nylon_g = round(total_cm3 * 1.01, 2)    # PA12 nylon (1.01 g/cm³)
    fdm_pla_g = round(total_cm3 * 1.24, 2)      # PLA/PETG filament (1.24 g/cm³)
    sla_cost_cny = round(max(10.0, sla_resin_g * 0.60), 2)
    nylon_cost_cny = round(max(15.0, sls_nylon_g * 1.10), 2)
    return {
        "total_volume_cm3": round(total_cm3, 2),
        "sla_9600_resin_mass_g": sla_resin_g,
        "sls_pa12_nylon_mass_g": sls_nylon_g,
        "fdm_pla_mass_g": fdm_pla_g,
        "estimated_sla_cost_cny": sla_cost_cny,
        "estimated_nylon_cost_cny": nylon_cost_cny,
    }


def is_keyswitch_socket(comp: ComponentSpec) -> bool:
    """Detect mechanical keyboard switch / hot-swap socket footprints requiring a 14x14mm top plate cutout."""
    pkg_up = (comp.package or "").upper()
    val_up = (comp.value or "").upper()
    return any(k in pkg_up or k in val_up for k in ("轴座", "KEYSWITCH", "HOTSWAP", "KAILH", "CHERRY"))


def compute_effective_shell_board(ir: MecadIR) -> tuple[BoardOutlineSpec, float]:
    """Compute an overhang-safe effective board XY envelope and corner-safe inner cavity radius.

    Envelopes daughterboard modules that overhang the main FR-4 outline while allowing USB-C
    ports and side-actuated edge switches to penetrate the enclosure side walls cleanly.
    """
    bd = ir.board
    ep = ir.enclosure_params
    min_x, min_y = bd.min_x_mm, bd.min_y_mm
    max_x, max_y = bd.max_x_mm, bd.max_y_mm

    interior_comps: list[ComponentSpec] = []
    for c in ir.components:
        if c.category == "usb_c" or resolve_edge_connector_profile(c) is not None or (
            c.category == "button" and c.edge_facing is not None
        ):
            continue
        interior_comps.append(c)
        min_x = min(min_x, c.bbox_min_mm[0])
        min_y = min(min_y, c.bbox_min_mm[1])
        max_x = max(max_x, c.bbox_max_mm[0])
        max_y = max(max_y, c.bbox_max_mm[1])

    expanded_beyond_pcb = (
        (bd.min_x_mm - min_x) > 0.08
        or (bd.min_y_mm - min_y) > 0.08
        or (max_x - bd.max_x_mm) > 0.08
        or (max_y - bd.max_y_mm) > 0.08
    )
    eff_w = round(max_x - min_x, 4)
    eff_h = round(max_y - min_y, 4)
    eff_bd = BoardOutlineSpec(
        min_x_mm=round(min_x, 4),
        min_y_mm=round(min_y, 4),
        max_x_mm=round(max_x, 4),
        max_y_mm=round(max_y, 4),
        width_mm=eff_w,
        height_mm=eff_h,
        thickness_mm=bd.thickness_mm,
        corner_radius_mm=bd.corner_radius_mm,
        layers=bd.layers,
        shape_kind="rounded_rect" if expanded_beyond_pcb else bd.shape_kind,
        vertices_mm=(
            [[min_x, min_y], [max_x, min_y], [max_x, max_y], [min_x, max_y]]
            if expanded_beyond_pcb
            else bd.vertices_mm
        ),
    )

    base_r = max(bd.corner_radius_mm, 0.5)
    inner_r = base_r + ep.clearance_xy_mm
    cx0 = eff_bd.min_x_mm - ep.clearance_xy_mm
    cx1 = eff_bd.max_x_mm + ep.clearance_xy_mm
    cy0 = eff_bd.min_y_mm - ep.clearance_xy_mm
    cy1 = eff_bd.max_y_mm + ep.clearance_xy_mm
    for c in interior_comps:
        dx = min(max(0.0, c.bbox_min_mm[0] - cx0), max(0.0, cx1 - c.bbox_max_mm[0]))
        dy = min(max(0.0, c.bbox_min_mm[1] - cy0), max(0.0, cy1 - c.bbox_max_mm[1]))
        if dx < inner_r and dy < inner_r:
            max_safe_r = max(0.45, (min(dx, dy) - 0.12) / 0.30)
            inner_r = min(inner_r, round(max_safe_r, 3))

    return (eff_bd, inner_r)


def _conformal_prism(
    bd: BoardOutlineSpec,
    expand_mm: float,
    z_min: float,
    height: float,
    corner_r_mm: float,
) -> Part:
    """Extrude a 2D board footprint expanded outward by `expand_mm` across `z in [z_min, z_min+height]`."""
    if bd.shape_kind == "circle":
        bcx = 0.5 * (bd.min_x_mm + bd.max_x_mm)
        bcy = 0.5 * (bd.min_y_mm + bd.max_y_mm)
        rad = max(2.0, 0.5 * max(bd.width_mm, bd.height_mm) + expand_mm)
        return Cylinder(
            rad, height, align=(Align.CENTER, Align.CENTER, Align.MIN)
        ).move(Location((bcx, bcy, z_min)))

    if bd.shape_kind == "polygon" and len(bd.vertices_mm) >= 4:
        try:
            pts = [(float(v[0]), float(v[1])) for v in bd.vertices_mm]
            if pts[0] == pts[-1] and len(pts) > 3:
                pts = pts[:-1]
            with BuildPart() as bp:
                with BuildSketch(Plane.XY.offset(z_min)):
                    Polygon(*pts, align=None)
                    if abs(expand_mm) > 1e-4:
                        offset(amount=expand_mm, kind=Kind.ARC)
                extrude(amount=height)
            if bp.part.is_valid and bp.part.volume > 0:
                return bp.part
        except Exception:
            pass

    bcx = 0.5 * (bd.min_x_mm + bd.max_x_mm)
    bcy = 0.5 * (bd.min_y_mm + bd.max_y_mm)
    w = bd.width_mm + 2.0 * expand_mm
    l = bd.height_mm + 2.0 * expand_mm
    safe_r = max(0.08, min(corner_r_mm, min(w, l) * 0.45))
    with BuildPart() as bp:
        with BuildSketch(Plane.XY.offset(z_min)):
            with Locations((bcx, bcy)):
                RectangleRounded(w, l, safe_r)
        extrude(amount=height)
    return bp.part


def _usb_cutters_for_component(
    comp: ComponentSpec,
    board_min_x: float,
    board_max_x: float,
    board_min_y: float,
    board_max_y: float,
    wall_mm: float,
    clear_xy_mm: float,
    port_wall_mm: float,
    open_w: float,
    open_h: float,
    rec_w: float,
    rec_h: float,
    free_tongue_mm: float = 1.65,
) -> tuple[Part, Part, Part]:
    """Build `(through_opening, overmould_recess, plug_insertion_sweep)` solids in 3D STEP frame.

    Standard USB-C cable specs:
    - Plastic overmould: `12.2 x 6.5 mm` stopping at `recess_stop_x`;
    - Exposed metal plug tongue: `6.65 mm` standard length (`8.4 x 2.6 mm` cross-section), requiring at least
      `4.8 mm` insertion depth inside the receptacle mouth (`comp.bbox_min_mm[0]`) to latch electrically!
      So if a USB-C socket is recessed too far from the board edge (`inset > 1.8 mm`), the external
      cable overmould hits the enclosure recess wall BEFORE the tongue seats to depth -> `plug_sweep`
      extends to `tongue_seated_x = comp.bbox_min_mm[0] + 4.8 - 6.65 = comp.bbox_min_mm[0] - 1.85`?
      More directly: when fully seated on the PCB receptacle (`mouth_x = comp.bbox_min_mm[0]`),
      the cable's `6.65 mm` metal tongue protrudes `1.85 mm` outside `mouth_x`, meaning the cable's
      plastic overmould shoulder MUST reach `shoulder_x = mouth_x - 1.85 mm`!!
      If `recess_stop_x < shoulder_x` (good: thin wall & flush connector!), the plug seats with zero block;
      if `mouth_x` is recessed inward on the PCB (`mouth_x >> board_min_x`), `shoulder_x > recess_stop_x`,
      so the `12.2 x 6.5 mm` overmould physically collides with the enclosure wall (`blocked_volume > 0`)!
    """
    cx = 0.5 * (comp.bbox_min_mm[0] + comp.bbox_max_mm[0])
    cy = 0.5 * (comp.bbox_min_mm[1] + comp.bbox_max_mm[1])
    cz = 0.5 * (comp.bbox_min_mm[2] + comp.bbox_max_mm[2])
    facing = comp.edge_facing or "left"

    comp_wx = comp.bbox_max_mm[0] - comp.bbox_min_mm[0]
    comp_wy = comp.bbox_max_mm[1] - comp.bbox_min_mm[1]
    comp_hz = comp.bbox_max_mm[2] - comp.bbox_min_mm[2]
    span_along = comp_wy if facing in ("left", "right") else comp_wx
    open_w = max(open_w, span_along + 0.50)
    open_h = max(open_h, comp_hz + 0.50)
    rec_w = max(rec_w, open_w + 2.40)
    rec_h = max(rec_h, open_h + 2.40)

    recess_depth = max(0.2, wall_mm - port_wall_mm) + 2.5
    plug_len = 22.0
    max_free_tongue_outside_mouth = free_tongue_mm
    plug_overmould_w = max(2.4, rec_w - 0.60)
    plug_overmould_h = max(1.8, rec_h - 0.50)
    tongue_w = max(1.2, open_w - 1.20)
    tongue_h = max(1.0, open_h - 1.20)
    max_wall_before_shoulder = max(0.45, max_free_tongue_outside_mouth - 0.03)

    if facing == "left":
        inner_wall_x = board_min_x - clear_xy_mm
        inset = max(0.0, comp.bbox_min_mm[0] - board_min_x)
        eff_port_wall = (
            max(0.35, min(port_wall_mm, max_wall_before_shoulder - clear_xy_mm - inset))
            if inset <= 1.15
            else port_wall_mm
        )
        recess_stop_x = inner_wall_x - eff_port_wall
        if comp.locked:
            recess_stop_x = max(recess_stop_x, comp.bbox_min_mm[0] - 1.50)
        recess_depth = max(recess_depth, abs(recess_stop_x - (inner_wall_x - wall_mm)) + 2.5)
        opening = Box(
            wall_mm + 8.0, open_w, open_h, align=(Align.CENTER, Align.CENTER, Align.CENTER)
        ).move(Location((inner_wall_x - 0.5 * wall_mm, cy, cz)))
        recess = Box(
            recess_depth, rec_w, rec_h, align=(Align.MAX, Align.CENTER, Align.CENTER)
        ).move(Location((recess_stop_x, cy, cz)))

        # Required overmould front face X when cable plug is fully mated into `comp`!
        required_overmould_front_x = comp.bbox_min_mm[0] - max_free_tongue_outside_mouth
        overmould_sweep = Box(
            plug_len, plug_overmould_w, plug_overmould_h, align=(Align.MAX, Align.CENTER, Align.CENTER)
        ).move(Location((required_overmould_front_x, cy, cz)))
        tongue_sweep = Box(
            max(0.2, max_free_tongue_outside_mouth - 0.10), tongue_w, tongue_h, align=(Align.MIN, Align.CENTER, Align.CENTER)
        ).move(Location((required_overmould_front_x, cy, cz)))
        return (opening, recess, overmould_sweep.fuse(tongue_sweep))

    if facing == "right":
        inner_wall_x = board_max_x + clear_xy_mm
        inset = max(0.0, board_max_x - comp.bbox_max_mm[0])
        eff_port_wall = (
            max(0.35, min(port_wall_mm, max_wall_before_shoulder - clear_xy_mm - inset))
            if inset <= 1.15
            else port_wall_mm
        )
        recess_stop_x = inner_wall_x + eff_port_wall
        if comp.locked:
            recess_stop_x = min(recess_stop_x, comp.bbox_max_mm[0] + 1.50)
        recess_depth = max(recess_depth, abs((inner_wall_x + wall_mm) - recess_stop_x) + 2.5)
        opening = Box(
            wall_mm + 8.0, open_w, open_h, align=(Align.CENTER, Align.CENTER, Align.CENTER)
        ).move(Location((inner_wall_x + 0.5 * wall_mm, cy, cz)))
        recess = Box(
            recess_depth, rec_w, rec_h, align=(Align.MIN, Align.CENTER, Align.CENTER)
        ).move(Location((recess_stop_x, cy, cz)))
        required_overmould_front_x = comp.bbox_max_mm[0] + max_free_tongue_outside_mouth
        overmould_sweep = Box(
            plug_len, plug_overmould_w, plug_overmould_h, align=(Align.MIN, Align.CENTER, Align.CENTER)
        ).move(Location((required_overmould_front_x, cy, cz)))
        tongue_sweep = Box(
            max(0.2, max_free_tongue_outside_mouth - 0.10), tongue_w, tongue_h, align=(Align.MAX, Align.CENTER, Align.CENTER)
        ).move(Location((required_overmould_front_x, cy, cz)))
        return (opening, recess, overmould_sweep.fuse(tongue_sweep))

    if facing == "front":
        inner_wall_y = board_min_y - clear_xy_mm
        inset = max(0.0, comp.bbox_min_mm[1] - board_min_y)
        eff_port_wall = (
            max(0.35, min(port_wall_mm, max_wall_before_shoulder - clear_xy_mm - inset))
            if inset <= 1.15
            else port_wall_mm
        )
        recess_stop_y = inner_wall_y - eff_port_wall
        if comp.locked:
            recess_stop_y = max(recess_stop_y, comp.bbox_min_mm[1] - 1.50)
        recess_depth = max(recess_depth, abs(recess_stop_y - (inner_wall_y - wall_mm)) + 2.5)
        opening = Box(
            open_w, wall_mm + 8.0, open_h, align=(Align.CENTER, Align.CENTER, Align.CENTER)
        ).move(Location((cx, inner_wall_y - 0.5 * wall_mm, cz)))
        recess = Box(
            rec_w, recess_depth, rec_h, align=(Align.CENTER, Align.MAX, Align.CENTER)
        ).move(Location((cx, recess_stop_y, cz)))
        req_y = comp.bbox_min_mm[1] - max_free_tongue_outside_mouth
        overmould_sweep = Box(
            plug_overmould_w, plug_len, plug_overmould_h, align=(Align.CENTER, Align.MAX, Align.CENTER)
        ).move(Location((cx, req_y, cz)))
        return (opening, recess, overmould_sweep)

    inner_wall_y = board_max_y + clear_xy_mm
    inset = max(0.0, board_max_y - comp.bbox_max_mm[1])
    eff_port_wall = (
        max(0.35, min(port_wall_mm, max_wall_before_shoulder - clear_xy_mm - inset))
        if inset <= 1.15
        else port_wall_mm
    )
    recess_stop_y = inner_wall_y + eff_port_wall
    if comp.locked:
        recess_stop_y = min(recess_stop_y, comp.bbox_max_mm[1] + 1.50)
    recess_depth = max(recess_depth, abs((inner_wall_y + wall_mm) - recess_stop_y) + 2.5)
    opening = Box(
        open_w, wall_mm + 8.0, open_h, align=(Align.CENTER, Align.CENTER, Align.CENTER)
    ).move(Location((cx, inner_wall_y + 0.5 * wall_mm, cz)))
    recess = Box(
        rec_w, recess_depth, rec_h, align=(Align.CENTER, Align.MIN, Align.CENTER)
    ).move(Location((cx, recess_stop_y, cz)))
    req_y = comp.bbox_max_mm[1] + max_free_tongue_outside_mouth
    overmould_sweep = Box(
        plug_overmould_w, plug_len, plug_overmould_h, align=(Align.CENTER, Align.MIN, Align.CENTER)
    ).move(Location((cx, req_y, cz)))
    return (opening, recess, overmould_sweep)


def _side_button_cutter_for_component(
    comp: ComponentSpec,
    eff_bd: BoardOutlineSpec,
    wall_mm: float,
    clear_xy_mm: float,
) -> Part:
    """Build a through-wall cutout solid for a side-actuated tactile button or slide switch."""
    cx = 0.5 * (comp.bbox_min_mm[0] + comp.bbox_max_mm[0])
    cy = 0.5 * (comp.bbox_min_mm[1] + comp.bbox_max_mm[1])
    cz = 0.5 * (comp.bbox_min_mm[2] + comp.bbox_max_mm[2])
    wx = comp.bbox_max_mm[0] - comp.bbox_min_mm[0]
    wy = comp.bbox_max_mm[1] - comp.bbox_min_mm[1]
    hz = max(2.4, (comp.bbox_max_mm[2] - comp.bbox_min_mm[2]) + 1.20)
    facing = comp.edge_facing or "right"
    cut_depth = wall_mm + clear_xy_mm + max(wx, wy) + 5.0

    if facing == "left":
        return Box(cut_depth, max(4.2, wy + 1.40), hz, align=(Align.CENTER, Align.CENTER, Align.CENTER)).move(
            Location((eff_bd.min_x_mm - 0.5 * wall_mm, cy, cz))
        )
    if facing == "right":
        return Box(cut_depth, max(4.2, wy + 1.40), hz, align=(Align.CENTER, Align.CENTER, Align.CENTER)).move(
            Location((eff_bd.max_x_mm + 0.5 * wall_mm, cy, cz))
        )
    if facing == "front":
        return Box(max(4.2, wx + 1.40), cut_depth, hz, align=(Align.CENTER, Align.CENTER, Align.CENTER)).move(
            Location((cx, eff_bd.min_y_mm - 0.5 * wall_mm, cz))
        )
    return Box(max(4.2, wx + 1.40), cut_depth, hz, align=(Align.CENTER, Align.CENTER, Align.CENTER)).move(
        Location((cx, eff_bd.max_y_mm + 0.5 * wall_mm, cz))
    )


def _add_cantilever_button(
    top: Part,
    bx: float,
    by: float,
    btn_top_z: float,
    top_ceil_z: float,
    ext_z1: float,
    wall_mm: float,
) -> Part:
    """Cut a 3-sided U-slot flex beam in the top lid + fuse raised tactile cap & actuator plunger."""
    tongue_w = 5.6
    tongue_l = 8.5
    slot_gap = 1.0
    outer_w = tongue_w + 2.0 * slot_gap
    outer_l = tongue_l + slot_gap

    # Cut 3-sided U-slot (hinged at -Y end `by - tongue_l/2`, free tip around `(bx, by)`)
    # Shift U-box so button center `(bx, by)` sits near the free end of the cantilever beam!
    beam_cy = by - 1.8
    u_outer = Box(
        outer_w, outer_l, wall_mm + 3.0, align=(Align.CENTER, Align.CENTER, Align.MIN)
    ).move(Location((bx, beam_cy + 0.5 * slot_gap, top_ceil_z - 1.0)))
    u_keep = Box(
        tongue_w, tongue_l + 0.5, wall_mm + 4.0, align=(Align.CENTER, Align.MIN, Align.MIN)
    ).move(Location((bx, beam_cy - 0.5 * tongue_l - 0.2, top_ceil_z - 1.5)))
    u_slot_cutter = u_outer - u_keep
    top = top - u_slot_cutter

    # Raised exterior tactile button cap (`+0.8 mm` above `ext_z1`)
    cap = Cylinder(
        2.2, 0.8 + 0.4, align=(Align.CENTER, Align.CENTER, Align.MIN)
    ).move(Location((bx, by, ext_z1 - 0.4)))
    top = top.fuse(cap)

    # Internal actuator plunger stopping `0.35 mm` above switch stem (`0.000 mm³` rest collision!)
    plunger_bottom_z = btn_top_z + 0.35
    if top_ceil_z - plunger_bottom_z > 0.35:
        plunger = Cylinder(
            1.65, (top_ceil_z + 0.4) - plunger_bottom_z, align=(Align.CENTER, Align.CENTER, Align.MIN)
        ).move(Location((bx, by, plunger_bottom_z)))
        top = top.fuse(plunger)
    return top


def build_enclosure_solids(ir: MecadIR) -> dict[str, Any]:
    """Construct exact B-rep `bottom_shell`, `top_shell`, and `plug_sweeps` in `PCB.step` datum."""
    ep = ir.enclosure_params
    raw_bd = ir.board
    bd, inner_r = compute_effective_shell_board(ir)
    tf = ir.transform

    bcx = 0.5 * (bd.min_x_mm + bd.max_x_mm)
    bcy = 0.5 * (bd.min_y_mm + bd.max_y_mm)
    cav_expand = ep.clearance_xy_mm
    out_expand = ep.clearance_xy_mm + ep.wall_mm
    cav_w = bd.width_mm + 2.0 * cav_expand
    cav_l = bd.height_mm + 2.0 * cav_expand
    out_w = bd.width_mm + 2.0 * out_expand
    out_l = bd.height_mm + 2.0 * out_expand

    pcb_z0 = tf.pcb_bottom_z_mm
    pcb_z1 = tf.pcb_top_z_mm
    min_comp_z = min((c.bbox_min_mm[2] for c in ir.components), default=pcb_z0)
    eff_bot_clear_mm = max(ep.bottom_clearance_mm, round((pcb_z0 - min_comp_z) + 1.00, 3))
    bot_floor_z = round(pcb_z0 - eff_bot_clear_mm, 3)
    ext_z0 = round(bot_floor_z - ep.wall_mm, 3)

    edge_ports = [c for c in ir.components if resolve_edge_connector_profile(c, ep) is not None]
    usbc_parts = [c for c in edge_ports if c.category == "usb_c"] or edge_ports
    if usbc_parts:
        u0 = usbc_parts[0]
        u0_cz = round(0.5 * (u0.bbox_min_mm[2] + u0.bbox_max_mm[2]), 3)
        split_z = u0_cz if u0_cz >= pcb_z1 + 0.60 else round(pcb_z1 + 1.60, 3)
    else:
        split_z = round(pcb_z1 + 1.60, 3)

    max_comp_z = max((c.bbox_max_mm[2] for c in ir.components), default=pcb_z1 + 3.0)
    if ep.max_external_height_mm is not None:
        ext_z1 = round(ext_z0 + ep.max_external_height_mm, 3)
        top_ceil_z = round(ext_z1 - ep.wall_mm, 3)
    else:
        top_ceil_z = round(max(max_comp_z + ep.top_headroom_mm, split_z + 3.0), 3)
        ext_z1 = round(top_ceil_z + ep.wall_mm, 3)

    outer_r = inner_r + ep.wall_mm
    lip_thick = round(0.45 * ep.wall_mm, 3)
    lip_h = ep.rabbet_lip_height_mm
    seam_z_gap = 0.15

    # Automatically switch to hybrid/snap-fit if any hole is edge-starved (`< 2.2 mm`) or absent
    use_snap_fit = ep.fastening in ("snap_fit", "hybrid") or len(ir.mounting_holes) == 0
    if any(mh.edge_min_gap_mm < 2.2 for mh in ir.mounting_holes):
        use_snap_fit = True
    valid_boss_holes = [
        mh for mh in ir.mounting_holes if ep.fastening != "snap_fit" and mh.edge_min_gap_mm >= 1.9
    ]

    # =========================================================================
    # 1. BOTTOM SHELL
    # =========================================================================
    bot_main_h = (split_z - seam_z_gap) - ext_z0
    bottom = _conformal_prism(bd, out_expand, ext_z0, bot_main_h, outer_r)

    male_lip_top_z = split_z + lip_h - ep.rabbet_z_gap_mm
    male_lip = _conformal_prism(
        bd,
        cav_expand + lip_thick,
        split_z - seam_z_gap - 0.4,
        male_lip_top_z - (split_z - seam_z_gap - 0.4),
        inner_r + lip_thick,
    )
    bottom = bottom.fuse(male_lip)

    bot_cavity = _conformal_prism(
        bd,
        cav_expand,
        bot_floor_z,
        (male_lip_top_z - bot_floor_z) + 2.0,
        inner_r,
    )
    bottom = bottom - bot_cavity

    # PCB corner/edge support ledges when operating in pure snap-fit mode (trimmed clear of bottom components)
    if use_snap_fit:
        ledge_h = (pcb_z0 - 0.03) - (bot_floor_z - 0.2)
        if ledge_h > 0.3:
            raw_cx = 0.5 * (raw_bd.min_x_mm + raw_bd.max_x_mm)
            comp_keepouts: list[Part] = []
            for bc in ir.components:
                if bc.bbox_min_mm[2] < pcb_z0 + 0.05:
                    kw = (bc.bbox_max_mm[0] - bc.bbox_min_mm[0]) + 0.60
                    kl = (bc.bbox_max_mm[1] - bc.bbox_min_mm[1]) + 0.60
                    kh = (bc.bbox_max_mm[2] - bc.bbox_min_mm[2]) + 0.60
                    comp_keepouts.append(
                        Box(kw, kl, kh, align=(Align.MIN, Align.MIN, Align.MIN)).move(
                            Location((bc.bbox_min_mm[0] - 0.30, bc.bbox_min_mm[1] - 0.30, bc.bbox_min_mm[2] - 0.30))
                        )
                    )
            for sx in (-1.0, 1.0):
                for ly in (raw_bd.min_y_mm + 0.4, raw_bd.max_y_mm - 0.4):
                    cand_ledge = Box(
                        4.8, 1.5, ledge_h, align=(Align.CENTER, Align.CENTER, Align.MIN)
                    ).move(Location((raw_cx + sx * (0.28 * raw_bd.width_mm), ly, bot_floor_z - 0.2)))
                    for ko in comp_keepouts:
                        kbb = ko.bounding_box()
                        lbb = cand_ledge.bounding_box()
                        if not (
                            kbb.max.X <= lbb.min.X
                            or lbb.max.X <= kbb.min.X
                            or kbb.max.Y <= lbb.min.Y
                            or lbb.max.Y <= kbb.min.Y
                            or kbb.max.Z <= lbb.min.Z
                            or lbb.max.Z <= kbb.min.Z
                        ):
                            cand_ledge = cand_ledge - ko
                    if hasattr(cand_ledge, "volume") and float(cand_ledge.volume) > 0.5:
                        bottom = bottom.fuse(cand_ledge)

    # Bottom bosses + cruciform gusset ribs
    boss_top_z = pcb_z0 - 0.02
    boss_h = boss_top_z - (bot_floor_z - 0.3)
    rib_h = max(0.6, ep.bottom_clearance_mm - 0.45)
    rib_span = ep.boss_od_mm + 2.2

    for mh in valid_boss_holes:
        hx, hy = mh.step_x_mm, mh.step_y_mm
        boss_cyl = Cylinder(
            ep.boss_od_mm / 2.0, boss_h, align=(Align.CENTER, Align.CENTER, Align.MIN)
        ).move(Location((hx, hy, bot_floor_z - 0.3)))
        rib_x = Box(
            rib_span, ep.boss_rib_thickness_mm, rib_h + 0.3, align=(Align.CENTER, Align.CENTER, Align.MIN)
        ).move(Location((hx, hy, bot_floor_z - 0.3)))
        rib_y = Box(
            ep.boss_rib_thickness_mm, rib_span, rib_h + 0.3, align=(Align.CENTER, Align.CENTER, Align.MIN)
        ).move(Location((hx, hy, bot_floor_z - 0.3)))
        bottom = bottom.fuse(boss_cyl).fuse(rib_x).fuse(rib_y)

    # Trim any internal boss/rib strictly inside outer shell boundary
    outer_keep_bot = _conformal_prism(
        bd, out_expand, ext_z0 - 0.5, (male_lip_top_z - ext_z0) + 2.0, outer_r
    )
    bottom = bottom & outer_keep_bot

    for mh in valid_boss_holes:
        hx, hy = mh.step_x_mm, mh.step_y_mm
        insert_bore = Cylinder(
            ep.boss_id_mm / 2.0, eff_bot_clear_mm + 0.8, align=(Align.CENTER, Align.CENTER, Align.MAX)
        ).move(Location((hx, hy, boss_top_z + 0.2)))
        bottom = bottom - insert_bore

    # Optional MCAD-side local boss/rib D-cut keepout around locked or DRC-unroutable components
    dcut_targets = set(ep.boss_dcut_keepout_targets or [])
    dcut_keepout_boxes: list[Part] = []
    if dcut_targets:
        for comp in ir.components:
            if comp.designator in dcut_targets:
                kw = max(0.4, (comp.bbox_max_mm[0] - comp.bbox_min_mm[0]) + 0.70)
                kl = max(0.4, (comp.bbox_max_mm[1] - comp.bbox_min_mm[1]) + 0.70)
                kh = max(0.4, (comp.bbox_max_mm[2] - comp.bbox_min_mm[2]) + 0.70)
                kbox = Box(kw, kl, kh, align=(Align.MIN, Align.MIN, Align.MIN)).move(
                    Location((comp.bbox_min_mm[0] - 0.35, comp.bbox_min_mm[1] - 0.35, comp.bbox_min_mm[2] - 0.35))
                )
                dcut_keepout_boxes.append(kbox)
                bottom = bottom - kbox

    # Topology Option B: `desktop_tilt` (15°–35° ergonomic wedge pedestal under bottom shell!)
    wedge_drop_mm = 0.0
    if ep.topology == "desktop_tilt" and ep.tilt_deg > 1.0:
        tilt_rad = math.radians(min(40.0, max(10.0, ep.tilt_deg)))
        wedge_drop_mm = round(out_l * math.tan(tilt_rad), 3)
        # Extrude full footprint downward by `wedge_drop_mm`, then slice with angled desk plane
        pedestal = _conformal_prism(bd, out_expand, ext_z0 - wedge_drop_mm, wedge_drop_mm + 0.4, outer_r)
        # Core out interior of pedestal leaving 2.2 mm skirt wall for light weight & zero warp
        ped_core = _conformal_prism(
            bd, out_expand - 2.2, ext_z0 - wedge_drop_mm - 1.0, wedge_drop_mm + 0.6, max(0.5, outer_r - 2.2)
        )
        pedestal = pedestal - ped_core
        # Angled plane passing through front bottom edge `(bcx, bd.min_y_mm - out_expand, ext_z0)`
        # tilting downward toward rear `(bd.max_y_mm + out_expand, ext_z0 - wedge_drop_mm)`:
        front_y = bd.min_y_mm - out_expand
        cut_plane = Plane(
            origin=(bcx, front_y, ext_z0),
            x_dir=(1.0, 0.0, 0.0),
            z_dir=(0.0, math.sin(tilt_rad), -math.cos(tilt_rad)),
        )
        half_space_cutter = Box(
            out_w + 40.0, out_l * 3.0, wedge_drop_mm * 3.0 + 20.0,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        )
        half_space_cutter = cut_plane.from_local_coords(half_space_cutter)
        pedestal = pedestal - half_space_cutter
        bottom = bottom.fuse(pedestal)

    # Topology Option C: `flange_mount` (external M4 slotted wall/panel mounting ears)
    if ep.topology == "flange_mount":
        ear_w, ear_l, ear_h = 10.0, 14.0, 3.6
        for sy in (-1.0, 1.0):
            ey = bcy + sy * (0.5 * out_l + 0.5 * ear_w - 1.2)
            for sx in (-1.0, 1.0):
                ex = bcx + sx * (0.30 * out_w)
                ear = _conformal_prism(
                    BoardOutlineSpec(ex - 0.5 * ear_l, ey - 0.5 * ear_w, ex + 0.5 * ear_l, ey + 0.5 * ear_w, ear_l, ear_w),
                    0.0,
                    ext_z0,
                    ear_h,
                    2.5,
                )
                with BuildPart() as slot_bp:
                    with BuildSketch(Plane.XY.offset(ext_z0 - 0.5)):
                        with Locations((ex, ey)):
                            SlotOverall(7.2, 4.4)
                    extrude(amount=ear_h + 1.0)
                bottom = bottom.fuse(ear) - slot_bp.part

    # =========================================================================
    # 2. TOP SHELL
    # =========================================================================
    top_main_h = ext_z1 - (split_z + seam_z_gap)
    top = _conformal_prism(bd, out_expand, split_z + seam_z_gap, top_main_h, outer_r)

    top_cavity = _conformal_prism(
        bd, cav_expand, split_z - 1.0, (top_ceil_z - split_z) + 1.0, inner_r
    )
    top = top - top_cavity

    fem_expand = cav_expand + lip_thick + ep.rabbet_xy_gap_mm
    fem_pocket = _conformal_prism(
        bd, fem_expand, split_z - 0.5, lip_h + 0.5, inner_r + lip_thick + ep.rabbet_xy_gap_mm
    )
    top = top - fem_pocket

    # Add snap-fit retention bumps & pockets on front/rear male lip & female pocket when active
    if use_snap_fit:
        bump_y_front = bd.min_y_mm - cav_expand - lip_thick
        bump_y_rear = bd.max_y_mm + cav_expand + lip_thick
        snap_z = split_z + 0.55 * lip_h
        for sy_pos, sign_y in ((bump_y_front, -1.0), (bump_y_rear, 1.0)):
            # Male bump on bottom lip (protruding 0.35 mm outward, leaving 0.20mm-clearance catch pocket in top)
            bump = Box(
                7.6, 0.55, 0.75, align=(Align.CENTER, Align.CENTER, Align.CENTER)
            ).move(Location((bcx, sy_pos + sign_y * 0.10, snap_z)))
            pocket = Box(
                8.2, 0.85, 1.15, align=(Align.CENTER, Align.CENTER, Align.CENTER)
            ).move(Location((bcx, sy_pos + sign_y * (0.10 + ep.rabbet_xy_gap_mm), snap_z)))
            bottom = bottom.fuse(bump)
            top = top - pocket

    # Top clamping standoffs over valid boss mounting holes
    clamp_bottom_z = pcb_z1 + 0.02
    clamp_h = (top_ceil_z + 0.4) - clamp_bottom_z
    screw_clear_r = 1.40
    cbore_r = 2.60
    cbore_depth = min(1.2, ep.wall_mm * 0.55)

    for mh in valid_boss_holes:
        hx, hy = mh.step_x_mm, mh.step_y_mm
        clamp_post = Cylinder(
            ep.top_clamp_collar_od_mm / 2.0, clamp_h, align=(Align.CENTER, Align.CENTER, Align.MIN)
        ).move(Location((hx, hy, clamp_bottom_z)))
        # Conformal D-cut inside inner cavity (`cav_expand - 0.12 mm`) so edge-starved posts never poke into rabbet lip!
        cavity_keep = _conformal_prism(
            bd, cav_expand - 0.12, clamp_bottom_z - 0.1, clamp_h + 0.2, max(0.3, inner_r - 0.12)
        )
        top = top.fuse(clamp_post & cavity_keep)

    outer_keep_top = _conformal_prism(
        bd, out_expand, clamp_bottom_z - 0.5, (ext_z1 - clamp_bottom_z) + 1.0, outer_r
    )
    top = top & outer_keep_top

    for mh in valid_boss_holes:
        hx, hy = mh.step_x_mm, mh.step_y_mm
        thru_screw = Cylinder(
            screw_clear_r, (ext_z1 - clamp_bottom_z) + 2.0, align=(Align.CENTER, Align.CENTER, Align.MIN)
        ).move(Location((hx, hy, clamp_bottom_z - 0.5)))
        head_cbore = Cylinder(
            cbore_r, cbore_depth + 0.5, align=(Align.CENTER, Align.CENTER, Align.MAX)
        ).move(Location((hx, hy, ext_z1 + 0.5)))
        top = top - thru_screw - head_cbore

    for kbox in dcut_keepout_boxes:
        top = top - kbox

    # =========================================================================
    # 3. INTERACTIVE CUTOUTS, CANTILEVER BUTTONS, OLED WINDOW & THERMAL LOUVERS
    # =========================================================================
    plug_sweeps: dict[str, Part] = {}
    keepout_xy_zones: list[tuple[float, float, float, float]] = []
    for mh in valid_boss_holes:
        r_keep = 0.5 * ep.top_clamp_collar_od_mm + 1.2
        keepout_xy_zones.append((mh.step_x_mm - r_keep, mh.step_y_mm - r_keep, mh.step_x_mm + r_keep, mh.step_y_mm + r_keep))

    top_buttons = [c for c in ir.components if c.category == "button" and c.layer == "top"]
    top_leds = [c for c in ir.components if c.category == "led" and c.layer == "top"]

    # If board features a dense LED matrix (> 8 top LEDs, e.g. 32x8 LED badge), cut a single clean matrix viewing window!
    if len(top_leds) > 8:
        lx0 = min(c.bbox_min_mm[0] for c in top_leds) - 1.2
        ly0 = min(c.bbox_min_mm[1] for c in top_leds) - 1.2
        lx1 = max(c.bbox_max_mm[0] for c in top_leds) + 1.2
        ly1 = max(c.bbox_max_mm[1] for c in top_leds) + 1.2
        mcx, mcy = 0.5 * (lx0 + lx1), 0.5 * (ly0 + ly1)
        mw, ml = max(6.0, lx1 - lx0), max(4.0, ly1 - ly0)
        with BuildPart() as mwin_bp:
            with BuildSketch(Plane.XY.offset(top_ceil_z - 1.0)):
                with Locations((mcx, mcy)):
                    RectangleRounded(mw, ml, min(1.2, 0.3 * min(mw, ml)))
            extrude(amount=ep.wall_mm + 3.0)
        top = top - mwin_bp.part
        keepout_xy_zones.append((lx0 - 1.5, ly0 - 1.5, lx1 + 1.5, ly1 + 1.5))

    vent_count = 0
    for comp in ir.components:
        cx = 0.5 * (comp.bbox_min_mm[0] + comp.bbox_max_mm[0])
        cy = 0.5 * (comp.bbox_min_mm[1] + comp.bbox_max_mm[1])

        conn_prof = resolve_edge_connector_profile(comp, ep)
        if conn_prof is not None:
            opening, recess, sweep_solid = _usb_cutters_for_component(
                comp=comp,
                board_min_x=bd.min_x_mm,
                board_max_x=bd.max_x_mm,
                board_min_y=bd.min_y_mm,
                board_max_y=bd.max_y_mm,
                wall_mm=ep.wall_mm,
                clear_xy_mm=ep.clearance_xy_mm,
                port_wall_mm=conn_prof["port_wall"],
                open_w=conn_prof["open_w"],
                open_h=conn_prof["open_h"],
                rec_w=conn_prof["rec_w"],
                rec_h=conn_prof["rec_h"],
                free_tongue_mm=conn_prof["free_tongue"],
            )
            bottom = bottom - opening - recess
            top = top - opening - recess
            plug_sweeps[comp.designator] = sweep_solid

        elif is_keyswitch_socket(comp):
            # Standard Cherry MX 14.0mm (+0.2mm print tolerance) keyswitch top-plate cutout
            kx, ky = comp.step_x_mm, comp.step_y_mm
            with BuildPart() as mx_bp:
                with BuildSketch(Plane.XY.offset(top_ceil_z - 1.2)):
                    with Locations((kx, ky)):
                        RectangleRounded(14.2, 14.2, 0.5)
                extrude(amount=ep.wall_mm + 3.5)
            top = top - mx_bp.part
            keepout_xy_zones.append((kx - 8.0, ky - 8.0, kx + 8.0, ky + 8.0))

        elif comp.category == "oled_display" and comp.layer == "top":
            win_w = max(8.0, comp.body_width_mm - 2.4)
            win_l = max(6.0, comp.body_length_mm - 5.0)
            bezel_w = win_w + 2.4
            bezel_l = win_l + 2.4
            with BuildPart() as win_bp:
                with BuildSketch(Plane.XY.offset(top_ceil_z - 1.0)):
                    with Locations((cx, cy)):
                        RectangleRounded(win_w, win_l, 0.8)
                extrude(amount=ep.wall_mm + 3.0)
            with BuildPart() as bez_bp:
                with BuildSketch(Plane.XY.offset(ext_z1 - 0.9)):
                    with Locations((cx, cy)):
                        RectangleRounded(bezel_w, bezel_l, 1.4)
                extrude(amount=1.8)
            top = top - win_bp.part - bez_bp.part
            keepout_xy_zones.append((cx - 0.5 * bezel_w - 1.5, cy - 0.5 * bezel_l - 1.5, cx + 0.5 * bezel_w + 1.5, cy + 0.5 * bezel_l + 1.5))

        elif comp.category == "button" and comp.edge_facing is not None:
            side_cut = _side_button_cutter_for_component(comp, bd, ep.wall_mm, ep.clearance_xy_mm)
            bottom = bottom - side_cut
            top = top - side_cut

        elif comp.category == "button" and comp.layer == "top":
            # Use circular shaft opening for tall rotary encoders / slide switches or tightly packed buttons
            near_other_btn = any(
                b.designator != comp.designator
                and math.hypot(
                    cx - 0.5 * (b.bbox_min_mm[0] + b.bbox_max_mm[0]),
                    cy - 0.5 * (b.bbox_min_mm[1] + b.bbox_max_mm[1]),
                )
                < 8.5
                for b in top_buttons
            )
            near_edge = (
                (cx - bd.min_x_mm) < 5.5
                or (bd.max_x_mm - cx) < 5.5
                or (cy - bd.min_y_mm) < 6.8
                or (bd.max_y_mm - cy) < 5.5
            )
            is_encoder_or_tall = "EC11" in comp.package.upper() or comp.height_mm > 8.5
            if ep.cantilever_buttons and not near_other_btn and not near_edge and not is_encoder_or_tall:
                top = _add_cantilever_button(
                    top=top,
                    bx=cx,
                    by=cy,
                    btn_top_z=comp.bbox_max_mm[2],
                    top_ceil_z=top_ceil_z,
                    ext_z1=ext_z1,
                    wall_mm=ep.wall_mm,
                )
                keepout_xy_zones.append((cx - 5.5, cy - 7.5, cx + 5.5, cy + 5.5))
            else:
                hole_r = 3.8 if "EC11" in comp.package.upper() else 2.3
                btn_hole = Cylinder(
                    hole_r, ep.wall_mm + 4.0, align=(Align.CENTER, Align.CENTER, Align.MIN)
                ).move(Location((cx, cy, top_ceil_z - 1.0)))
                finger_well = Cylinder(
                    hole_r + 1.8, 1.4, align=(Align.CENTER, Align.CENTER, Align.MAX)
                ).move(Location((cx, cy, ext_z1 + 0.5)))
                top = top - btn_hole - finger_well
                keepout_xy_zones.append((cx - (hole_r + 2.5), cy - (hole_r + 2.5), cx + (hole_r + 2.5), cy + (hole_r + 2.5)))

        elif comp.category == "led" and comp.layer == "top" and len(top_leds) <= 8:
            led_port = Cylinder(
                1.3, ep.wall_mm + 3.0, align=(Align.CENTER, Align.CENTER, Align.MIN)
            ).move(Location((cx, cy, top_ceil_z - 1.0)))
            top = top - led_port
            keepout_xy_zones.append((cx - 2.5, cy - 2.5, cx + 2.5, cy + 2.5))

    # Conformal Top Skylight Cutouts for tall components under tight `--max-height` when cutouts are permitted
    skylight_count = 0
    skylight_explicit = set(ep.skylight_cutout_targets or [])
    if not ep.forbid_cutout:
        for comp in ir.components:
            if comp.layer != "top":
                continue
            if comp.category in ("usb_c", "oled_display", "button") or is_keyswitch_socket(comp):
                continue
            needs_sky = (comp.designator in skylight_explicit) or (
                ep.max_external_height_mm is not None and comp.bbox_max_mm[2] + 0.15 > top_ceil_z
            )
            if not needs_sky:
                continue
            cx_s = 0.5 * (comp.bbox_min_mm[0] + comp.bbox_max_mm[0])
            cy_s = 0.5 * (comp.bbox_min_mm[1] + comp.bbox_max_mm[1])
            sky_w = max(3.6, (comp.bbox_max_mm[0] - comp.bbox_min_mm[0]) + 1.40)
            sky_l = max(3.6, (comp.bbox_max_mm[1] - comp.bbox_min_mm[1]) + 1.40)
            with BuildPart() as sky_bp:
                with BuildSketch(Plane.XY.offset(top_ceil_z - 1.2)):
                    with Locations((cx_s, cy_s)):
                        RectangleRounded(sky_w, sky_l, min(0.8, 0.3 * min(sky_w, sky_l)))
                extrude(amount=ep.wall_mm + 4.0)
            top = top - sky_bp.part
            keepout_xy_zones.append(
                (cx_s - 0.5 * sky_w - 1.5, cy_s - 0.5 * sky_l - 1.5, cx_s + 0.5 * sky_w + 1.5, cy_s + 0.5 * sky_l + 1.5)
            )
            skylight_count += 1

    # Cut thermal convection louver slots above high-heat ICs (`power_mw >= 500`)
    if ep.thermal_vents:
        hot_parts = [c for c in ir.components if c.power_mw >= 500.0 or c.category == "power_ic"]
        for hc in hot_parts:
            hcx = 0.5 * (hc.bbox_min_mm[0] + hc.bbox_max_mm[0])
            hcy = 0.5 * (hc.bbox_min_mm[1] + hc.bbox_max_mm[1])
            slot_len = 8.4
            slot_w = 1.4
            for k in (-1.5, -0.5, 0.5, 1.5):
                sx = hcx + k * 2.8
                sy = hcy
                # Skip slot if overlapping any button/OLED/LED/boss keepout
                s_min_x, s_max_x = sx - 0.5 * slot_w, sx + 0.5 * slot_w
                s_min_y, s_max_y = sy - 0.5 * slot_len, sy + 0.5 * slot_len
                if s_min_x < bd.min_x_mm + 2.0 or s_max_x > bd.max_x_mm - 2.0:
                    continue
                if any(
                    not (s_max_x < zx0 or s_min_x > zx1 or s_max_y < zy0 or s_min_y > zy1)
                    for zx0, zy0, zx1, zy1 in keepout_xy_zones
                ):
                    continue
                with BuildPart() as vent_bp:
                    with BuildSketch(Plane.XY.offset(top_ceil_z - 0.8)):
                        with Locations((sx, sy)):
                            RectangleRounded(slot_w, slot_len, 0.65)
                    extrude(amount=ep.wall_mm + 2.0)
                top = top - vent_bp.part
                vent_count += 1

    # Finishing outer chamfers
    if ep.topology == "standard":
        try:
            with BuildPart() as bp_bot:
                bp_bot.add(bottom)
                chamfer(bp_bot.part.faces().sort_by(Axis.Z)[0].outer_wire().edges(), length=0.6)
            if bp_bot.part.is_valid:
                bottom = bp_bot.part
        except Exception:
            pass

    stackup = {
        "topology": ep.topology,
        "tilt_deg": ep.tilt_deg,
        "fastening_effective": "snap_fit" if not valid_boss_holes else ("hybrid" if use_snap_fit else "screw_boss"),
        "cantilever_buttons": ep.cantilever_buttons,
        "thermal_vent_slots": vent_count,
        "skylight_cutouts": skylight_count,
        "boss_dcut_reliefs": len(dcut_keepout_boxes),
        "outer_width_mm": round(out_w, 3),
        "outer_length_mm": round(out_l, 3),
        "outer_height_mm": round((ext_z1 - ext_z0) + wedge_drop_mm, 3),
        "ext_z0_mm": round(ext_z0 - wedge_drop_mm, 3),
        "bot_floor_z_mm": round(bot_floor_z, 3),
        "pcb_z0_mm": round(pcb_z0, 3),
        "pcb_z1_mm": round(pcb_z1, 3),
        "split_z_mm": round(split_z, 3),
        "top_ceil_z_mm": round(top_ceil_z, 3),
        "ext_z1_mm": round(ext_z1, 3),
        "max_component_z_mm": round(max_comp_z, 3),
    }

    return {
        "bottom_shell": bottom,
        "top_shell": top,
        "plug_sweeps": plug_sweeps,
        "stackup": stackup,
    }


def _emit_parametric_script(ir_path_hint: str, out_py: Path) -> None:
    src = f'''"""Auto-generated parametric regeneration script for `{out_py.parent.name}`."""
from pathlib import Path
from mechpcb.schema import MecadIR
from mechpcb.mcad_generator import generate_enclosure

if __name__ == "__main__":
    ir = MecadIR.load(r"{ir_path_hint}")
    manifest = generate_enclosure(ir, Path(__file__).parent)
    print("Generated enclosure artifacts:", manifest)
'''
    out_py.write_text(src, encoding="utf-8", newline="\n")


def generate_enclosure(ir: MecadIR, out_dir: str | Path) -> dict[str, Any]:
    """Build Top & Bottom shells and export `.STEP` (mated + desk pose) + `.STL` (support-free print bed)."""
    out_path = Path(out_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)

    built = build_enclosure_solids(ir)
    bottom: Part = built["bottom_shell"]
    top: Part = built["top_shell"]
    stackup: dict[str, Any] = built["stackup"]

    if not bottom.is_valid or bottom.volume <= 0:
        raise RuntimeError("Generated bottom_shell failed OpenCASCADE B-rep validity check")
    if not top.is_valid or top.volume <= 0:
        raise RuntimeError("Generated top_shell failed OpenCASCADE B-rep validity check")

    bot_step = out_path / "enclosure_bottom.step"
    top_step = out_path / "enclosure_top.step"
    asm_step = out_path / "enclosure_assembled.step"
    bot_stl = out_path / "enclosure_bottom_print.stl"
    top_stl = out_path / "enclosure_top_print.stl"
    param_py = out_path / "enclosure_parametric.py"

    export_step(bottom, str(bot_step))
    export_step(top, str(top_step))

    asm_children: list[Any] = [bottom, top]
    step_p = Path(ir.step_path)
    if step_p.is_file() and step_p.stat().st_size <= 3_500_000:
        pcb_shp = import_step(ir.step_path)
        asm_children.append(pcb_shp)
    asm_compound = Compound(children=asm_children)
    export_step(asm_compound, str(asm_step))

    # Support-free print bed orientations:
    # For `desktop_tilt`, rotating bottom shell by `+tilt_deg` about X puts the flat angled desk base on Z=0!
    ep = ir.enclosure_params
    if ep.topology == "desktop_tilt" and ep.tilt_deg > 1.0:
        bot_rot = bottom.moved(Location((0.0, 0.0, 0.0), (ep.tilt_deg, 0.0, 0.0)))
        bot_bb = bot_rot.bounding_box()
        bottom_print = bot_rot.moved(Location((0.0, 0.0, -bot_bb.min.Z)))
    else:
        bot_bb = bottom.bounding_box()
        bottom_print = bottom.moved(Location((0.0, 0.0, -bot_bb.min.Z)))
    export_stl(bottom_print, str(bot_stl))

    top_flipped = top.moved(Location((0.0, 0.0, 0.0), (180.0, 0.0, 0.0)))
    top_f_bb = top_flipped.bounding_box()
    top_print = top_flipped.moved(Location((0.0, 0.0, -top_f_bb.min.Z)))
    export_stl(top_print, str(top_stl))

    _emit_parametric_script((out_path.parent / "mecad_ir.json").as_posix(), param_py)

    bot_vol = round(float(bottom.volume), 3)
    top_vol = round(float(top.volume), 3)
    manifest = {
        "bottom_step": bot_step.as_posix(),
        "top_step": top_step.as_posix(),
        "assembled_step": asm_step.as_posix(),
        "bottom_print_stl": bot_stl.as_posix(),
        "top_print_stl": top_stl.as_posix(),
        "parametric_script": param_py.as_posix(),
        "bottom_volume_mm3": bot_vol,
        "top_volume_mm3": top_vol,
        "bottom_valid": bool(bottom.is_valid),
        "top_valid": bool(top.is_valid),
        "sanweihou_estimate": estimate_sanweihou_print_cost(bot_vol, top_vol),
        "stackup": stackup,
    }
    (out_path / "mcad_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    return manifest
