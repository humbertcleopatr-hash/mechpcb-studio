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


def _conformal_prism(
    bd: BoardOutlineSpec,
    expand_mm: float,
    z_min: float,
    height: float,
    corner_r_mm: float,
) -> Part:
    """Extrude a 2D board footprint expanded outward by `expand_mm` across `z in [z_min, z_min+height]`."""
    if bd.shape_kind == "polygon" and len(bd.vertices_mm) >= 4:
        pts = [(float(v[0]), float(v[1])) for v in bd.vertices_mm]
        if pts[0] == pts[-1] and len(pts) > 3:
            pts = pts[:-1]
        with BuildPart() as bp:
            with BuildSketch(Plane.XY.offset(z_min)):
                Polygon(*pts, align=None)
                if abs(expand_mm) > 1e-4:
                    offset(amount=expand_mm, kind=Kind.ARC)
            extrude(amount=height)
        return bp.part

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

    recess_depth = max(0.2, wall_mm - port_wall_mm) + 1.5
    plug_len = 22.0
    max_free_tongue_outside_mouth = 1.65  # mm: 6.65mm USB-C tongue minus 5.0mm mating engagement

    if facing == "left":
        inner_wall_x = board_min_x - clear_xy_mm
        recess_stop_x = inner_wall_x - port_wall_mm
        opening = Box(
            wall_mm + 6.0, open_w, open_h, align=(Align.CENTER, Align.CENTER, Align.CENTER)
        ).move(Location((inner_wall_x - 0.5 * wall_mm, cy, cz)))
        recess = Box(
            recess_depth, rec_w, rec_h, align=(Align.MAX, Align.CENTER, Align.CENTER)
        ).move(Location((recess_stop_x, cy, cz)))

        # Required overmould front face X when cable plug is fully mated into `comp`!
        required_overmould_front_x = comp.bbox_min_mm[0] - max_free_tongue_outside_mouth
        overmould_sweep = Box(
            plug_len, 12.2, 6.5, align=(Align.MAX, Align.CENTER, Align.CENTER)
        ).move(Location((required_overmould_front_x, cy, cz)))
        tongue_sweep = Box(
            max_free_tongue_outside_mouth - 0.10, 8.4, 2.6, align=(Align.MIN, Align.CENTER, Align.CENTER)
        ).move(Location((required_overmould_front_x, cy, cz)))
        return (opening, recess, overmould_sweep.fuse(tongue_sweep))

    if facing == "right":
        inner_wall_x = board_max_x + clear_xy_mm
        recess_stop_x = inner_wall_x + port_wall_mm
        opening = Box(
            wall_mm + 6.0, open_w, open_h, align=(Align.CENTER, Align.CENTER, Align.CENTER)
        ).move(Location((inner_wall_x + 0.5 * wall_mm, cy, cz)))
        recess = Box(
            recess_depth, rec_w, rec_h, align=(Align.MIN, Align.CENTER, Align.CENTER)
        ).move(Location((recess_stop_x, cy, cz)))
        required_overmould_front_x = comp.bbox_max_mm[0] + max_free_tongue_outside_mouth
        overmould_sweep = Box(
            plug_len, 12.2, 6.5, align=(Align.MIN, Align.CENTER, Align.CENTER)
        ).move(Location((required_overmould_front_x, cy, cz)))
        tongue_sweep = Box(
            max_free_tongue_outside_mouth - 0.10, 8.4, 2.6, align=(Align.MAX, Align.CENTER, Align.CENTER)
        ).move(Location((required_overmould_front_x, cy, cz)))
        return (opening, recess, overmould_sweep.fuse(tongue_sweep))

    if facing == "front":
        inner_wall_y = board_min_y - clear_xy_mm
        recess_stop_y = inner_wall_y - port_wall_mm
        opening = Box(
            open_w, wall_mm + 6.0, open_h, align=(Align.CENTER, Align.CENTER, Align.CENTER)
        ).move(Location((cx, inner_wall_y - 0.5 * wall_mm, cz)))
        recess = Box(
            rec_w, recess_depth, rec_h, align=(Align.CENTER, Align.MAX, Align.CENTER)
        ).move(Location((cx, recess_stop_y, cz)))
        req_y = comp.bbox_min_mm[1] - max_free_tongue_outside_mouth
        overmould_sweep = Box(
            12.2, plug_len, 6.5, align=(Align.CENTER, Align.MAX, Align.CENTER)
        ).move(Location((cx, req_y, cz)))
        return (opening, recess, overmould_sweep)

    inner_wall_y = board_max_y + clear_xy_mm
    recess_stop_y = inner_wall_y + port_wall_mm
    opening = Box(
        open_w, wall_mm + 6.0, open_h, align=(Align.CENTER, Align.CENTER, Align.CENTER)
    ).move(Location((cx, inner_wall_y + 0.5 * wall_mm, cz)))
    recess = Box(
        rec_w, recess_depth, rec_h, align=(Align.CENTER, Align.MIN, Align.CENTER)
    ).move(Location((cx, recess_stop_y, cz)))
    req_y = comp.bbox_max_mm[1] + max_free_tongue_outside_mouth
    overmould_sweep = Box(
        12.2, plug_len, 6.5, align=(Align.CENTER, Align.MIN, Align.CENTER)
    ).move(Location((cx, req_y, cz)))
    return (opening, recess, overmould_sweep)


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
    bd = ir.board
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
    bot_floor_z = pcb_z0 - ep.bottom_clearance_mm
    ext_z0 = bot_floor_z - ep.wall_mm

    usbc_parts = [c for c in ir.components if c.category == "usb_c"]
    if usbc_parts:
        u0 = usbc_parts[0]
        split_z = round(0.5 * (u0.bbox_min_mm[2] + u0.bbox_max_mm[2]), 3)
    else:
        split_z = round(pcb_z1 + 1.60, 3)

    max_comp_z = max((c.bbox_max_mm[2] for c in ir.components), default=pcb_z1 + 3.0)
    if ep.max_external_height_mm is not None:
        ext_z1 = round(ext_z0 + ep.max_external_height_mm, 3)
        top_ceil_z = round(ext_z1 - ep.wall_mm, 3)
    else:
        top_ceil_z = round(max(max_comp_z + ep.top_headroom_mm, split_z + 3.0), 3)
        ext_z1 = round(top_ceil_z + ep.wall_mm, 3)

    base_r = max(bd.corner_radius_mm, 0.5)
    inner_r = base_r + ep.clearance_xy_mm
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

    # PCB corner/edge support ledges when operating in pure snap-fit mode (or edge-starved corners)
    if use_snap_fit:
        ledge_h = (pcb_z0 - 0.03) - (bot_floor_z - 0.2)
        if ledge_h > 0.3:
            for sx in (-1.0, 1.0):
                ledge = Box(
                    5.0, 1.8, ledge_h, align=(Align.CENTER, Align.CENTER, Align.MIN)
                ).move(
                    Location(
                        (
                            bcx + sx * (0.28 * bd.width_mm),
                            bd.min_y_mm + 0.5,
                            bot_floor_z - 0.2,
                        )
                    )
                )
                ledge2 = Box(
                    5.0, 1.8, ledge_h, align=(Align.CENTER, Align.CENTER, Align.MIN)
                ).move(
                    Location(
                        (
                            bcx + sx * (0.28 * bd.width_mm),
                            bd.max_y_mm - 0.5,
                            bot_floor_z - 0.2,
                        )
                    )
                )
                bottom = bottom.fuse(ledge).fuse(ledge2)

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
            ep.boss_id_mm / 2.0, ep.bottom_clearance_mm + 0.8, align=(Align.CENTER, Align.CENTER, Align.MAX)
        ).move(Location((hx, hy, boss_top_z + 0.2)))
        bottom = bottom - insert_bore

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

    # =========================================================================
    # 3. INTERACTIVE CUTOUTS, CANTILEVER BUTTONS, OLED WINDOW & THERMAL LOUVERS
    # =========================================================================
    plug_sweeps: dict[str, Part] = {}
    keepout_xy_zones: list[tuple[float, float, float, float]] = []
    for mh in valid_boss_holes:
        r_keep = 0.5 * ep.top_clamp_collar_od_mm + 1.2
        keepout_xy_zones.append((mh.step_x_mm - r_keep, mh.step_y_mm - r_keep, mh.step_x_mm + r_keep, mh.step_y_mm + r_keep))

    vent_count = 0
    for comp in ir.components:
        cx = 0.5 * (comp.bbox_min_mm[0] + comp.bbox_max_mm[0])
        cy = 0.5 * (comp.bbox_min_mm[1] + comp.bbox_max_mm[1])

        if comp.category == "usb_c":
            opening, recess, sweep_solid = _usb_cutters_for_component(
                comp=comp,
                board_min_x=bd.min_x_mm,
                board_max_x=bd.max_x_mm,
                board_min_y=bd.min_y_mm,
                board_max_y=bd.max_y_mm,
                wall_mm=ep.wall_mm,
                clear_xy_mm=ep.clearance_xy_mm,
                port_wall_mm=ep.usbc_port_wall_max_mm,
                open_w=ep.usbc_opening_w_mm,
                open_h=ep.usbc_opening_h_mm,
                rec_w=ep.usbc_recess_w_mm,
                rec_h=ep.usbc_recess_h_mm,
            )
            bottom = bottom - opening - recess
            top = top - opening - recess
            plug_sweeps[comp.designator] = sweep_solid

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

        elif comp.category == "button" and comp.layer == "top":
            if ep.cantilever_buttons:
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
                btn_hole = Cylinder(
                    2.3, ep.wall_mm + 4.0, align=(Align.CENTER, Align.CENTER, Align.MIN)
                ).move(Location((cx, cy, top_ceil_z - 1.0)))
                finger_well = Cylinder(
                    4.2, 1.4, align=(Align.CENTER, Align.CENTER, Align.MAX)
                ).move(Location((cx, cy, ext_z1 + 0.5)))
                top = top - btn_hole - finger_well
                keepout_xy_zones.append((cx - 5.0, cy - 5.0, cx + 5.0, cy + 5.0))

        elif comp.category == "led" and comp.layer == "top":
            led_port = Cylinder(
                1.3, ep.wall_mm + 3.0, align=(Align.CENTER, Align.CENTER, Align.MIN)
            ).move(Location((cx, cy, top_ceil_z - 1.0)))
            top = top - led_port
            keepout_xy_zones.append((cx - 2.5, cy - 2.5, cx + 2.5, cy + 2.5))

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
    out_py.write_text(src, encoding="utf-8")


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
    if Path(ir.step_path).is_file():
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

    manifest = {
        "bottom_step": bot_step.as_posix(),
        "top_step": top_step.as_posix(),
        "assembled_step": asm_step.as_posix(),
        "bottom_print_stl": bot_stl.as_posix(),
        "top_print_stl": top_stl.as_posix(),
        "parametric_script": param_py.as_posix(),
        "bottom_volume_mm3": round(float(bottom.volume), 3),
        "top_volume_mm3": round(float(top.volume), 3),
        "bottom_valid": bool(bottom.is_valid),
        "top_valid": bool(top.is_valid),
        "stackup": stackup,
    }
    (out_path / "mcad_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest
