"""Module 2 (`mcad_generator`): Parametric DFM-compliant 3D PCB enclosure generator
powered by `build123d` (OpenCASCADE B-rep kernel).

Implements all rules from `pcb-enclosure-3d`:
- 2.0 mm wall thickness (multiple of 0.4 mm nozzle);
- 0.30 mm/side PCB-to-wall XY clearance;
- Rabbet interlocking lip with 0.20 mm XY clearance and 0.30 mm Z clearance;
- M2.5 heat-set insert bottom bosses (OD 6.0 mm / ID 3.6 mm) with cruciform gusset ribs
  + top clamping standoffs (OD 6.0 mm / ID 2.8 mm) + countersunk/counterbored screw wells;
- USB Type-C `9.6 x 3.8 mm` tongue opening PLUS `12.8 x 7.0 mm` outer cable overmould recess
  leaving `1.0 mm <= 1.2 mm` wall at the port;
- Interactive top apertures (finger-chamfered button well + LED indicator ports);
- Support-free flat print orientation for `.STL` plus mated `.STEP` assembly.
"""

from __future__ import annotations

import json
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
    Location,
    Locations,
    Mode,
    Part,
    Plane,
    RectangleRounded,
    chamfer,
    export_step,
    export_stl,
    extrude,
    import_step,
)

from mechpcb.schema import ComponentSpec, MecadIR


def _rounded_prism(
    cx: float,
    cy: float,
    z_min: float,
    width: float,
    length: float,
    height: float,
    radius: float,
) -> Part:
    """Create an XY-rounded vertical prism spanning `z in [z_min, z_min + height]`."""
    safe_r = max(0.05, min(radius, min(width, length) * 0.45))
    with BuildPart() as bp:
        with BuildSketch(Plane.XY.offset(z_min)):
            with Locations((cx, cy)):
                RectangleRounded(width, length, safe_r)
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

    The plug insertion sweep represents a real external USB-C cable (`12.4 x 6.6 mm` plastic
    overmould stopping against the recessed wall + `8.8 x 3.0 mm` metal tongue entering the socket)
    so `interference_solver` mathematically proves full cable seating!
    """
    cx = 0.5 * (comp.bbox_min_mm[0] + comp.bbox_max_mm[0])
    cy = 0.5 * (comp.bbox_min_mm[1] + comp.bbox_max_mm[1])
    cz = 0.5 * (comp.bbox_min_mm[2] + comp.bbox_max_mm[2])
    facing = comp.edge_facing or "left"

    recess_depth = max(0.2, wall_mm - port_wall_mm) + 1.5  # extend 1.5 mm outward for clean boolean cut
    plug_len = 22.0

    if facing == "left":
        inner_wall_x = board_min_x - clear_xy_mm
        outer_wall_x = inner_wall_x - wall_mm
        recess_stop_x = inner_wall_x - port_wall_mm
        # Through-opening across full wall + margin
        opening = Box(
            wall_mm + 4.0, open_w, open_h, align=(Align.CENTER, Align.CENTER, Align.CENTER)
        ).move(Location((inner_wall_x - 0.5 * wall_mm, cy, cz)))
        # Outer overmould pocket milled from outside down to `recess_stop_x`
        recess = Box(
            recess_depth,
            rec_w,
            rec_h,
            align=(Align.MAX, Align.CENTER, Align.CENTER),
        ).move(Location((recess_stop_x, cy, cz)))
        # External cable overmould sweep stopping 0.15 mm before recess floor
        overmould_sweep = Box(
            plug_len,
            12.2,
            6.5,
            align=(Align.MAX, Align.CENTER, Align.CENTER),
        ).move(Location((recess_stop_x - 0.15, cy, cz)))
        # Tongue corridor from recess floor to 0.2 mm before PCB connector face
        tongue_end_x = comp.bbox_min_mm[0] - 0.15
        tongue_len = max(0.5, tongue_end_x - (recess_stop_x - 0.5))
        tongue_sweep = Box(
            tongue_len,
            8.6,
            2.8,
            align=(Align.MIN, Align.CENTER, Align.CENTER),
        ).move(Location((recess_stop_x - 0.5, cy, cz)))
        plug_sweep = overmould_sweep.fuse(tongue_sweep)
        return (opening, recess, plug_sweep)

    if facing == "right":
        inner_wall_x = board_max_x + clear_xy_mm
        recess_stop_x = inner_wall_x + port_wall_mm
        opening = Box(
            wall_mm + 4.0, open_w, open_h, align=(Align.CENTER, Align.CENTER, Align.CENTER)
        ).move(Location((inner_wall_x + 0.5 * wall_mm, cy, cz)))
        recess = Box(
            recess_depth,
            rec_w,
            rec_h,
            align=(Align.MIN, Align.CENTER, Align.CENTER),
        ).move(Location((recess_stop_x, cy, cz)))
        overmould_sweep = Box(
            plug_len,
            12.2,
            6.5,
            align=(Align.MIN, Align.CENTER, Align.CENTER),
        ).move(Location((recess_stop_x + 0.15, cy, cz)))
        tongue_start_x = comp.bbox_max_mm[0] + 0.15
        tongue_len = max(0.5, (recess_stop_x + 0.5) - tongue_start_x)
        tongue_sweep = Box(
            tongue_len,
            8.6,
            2.8,
            align=(Align.MAX, Align.CENTER, Align.CENTER),
        ).move(Location((recess_stop_x + 0.5, cy, cz)))
        plug_sweep = overmould_sweep.fuse(tongue_sweep)
        return (opening, recess, plug_sweep)

    if facing == "front":
        inner_wall_y = board_min_y - clear_xy_mm
        recess_stop_y = inner_wall_y - port_wall_mm
        opening = Box(
            open_w, wall_mm + 4.0, open_h, align=(Align.CENTER, Align.CENTER, Align.CENTER)
        ).move(Location((cx, inner_wall_y - 0.5 * wall_mm, cz)))
        recess = Box(
            rec_w,
            recess_depth,
            rec_h,
            align=(Align.CENTER, Align.MAX, Align.CENTER),
        ).move(Location((cx, recess_stop_y, cz)))
        overmould_sweep = Box(
            12.2,
            plug_len,
            6.5,
            align=(Align.CENTER, Align.MAX, Align.CENTER),
        ).move(Location((cx, recess_stop_y - 0.15, cz)))
        return (opening, recess, overmould_sweep)

    inner_wall_y = board_max_y + clear_xy_mm
    recess_stop_y = inner_wall_y + port_wall_mm
    opening = Box(
        open_w, wall_mm + 4.0, open_h, align=(Align.CENTER, Align.CENTER, Align.CENTER)
    ).move(Location((cx, inner_wall_y + 0.5 * wall_mm, cz)))
    recess = Box(
        rec_w,
        recess_depth,
        rec_h,
        align=(Align.CENTER, Align.MIN, Align.CENTER),
    ).move(Location((cx, recess_stop_y, cz)))
    overmould_sweep = Box(
        12.2,
        plug_len,
        6.5,
        align=(Align.CENTER, Align.MIN, Align.CENTER),
    ).move(Location((cx, recess_stop_y + 0.15, cz)))
    return (opening, recess, overmould_sweep)


def build_enclosure_solids(ir: MecadIR) -> dict[str, Any]:
    """Construct exact B-rep `bottom_shell`, `top_shell`, and `plug_sweeps` in `PCB.step` datum."""
    ep = ir.enclosure_params
    bd = ir.board
    tf = ir.transform

    bcx = 0.5 * (bd.min_x_mm + bd.max_x_mm)
    bcy = 0.5 * (bd.min_y_mm + bd.max_y_mm)
    cav_w = bd.width_mm + 2.0 * ep.clearance_xy_mm
    cav_l = bd.height_mm + 2.0 * ep.clearance_xy_mm
    out_w = cav_w + 2.0 * ep.wall_mm
    out_l = cav_l + 2.0 * ep.wall_mm

    pcb_z0 = tf.pcb_bottom_z_mm
    pcb_z1 = tf.pcb_top_z_mm
    bot_floor_z = pcb_z0 - ep.bottom_clearance_mm
    ext_z0 = bot_floor_z - ep.wall_mm

    # Parting plane aligned with USB-C mid-height (or 1.6 mm above PCB top) for zero-overhang U-slots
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

    inner_r = max(0.6, ep.outer_fillet_r_mm - ep.wall_mm)
    lip_thick = round(0.45 * ep.wall_mm, 3)  # 0.90 mm male lip
    lip_h = ep.rabbet_lip_height_mm
    seam_z_gap = 0.15  # outer seam gap so clamping bosses take axial preload cleanly

    # =========================================================================
    # 1. BOTTOM SHELL
    # =========================================================================
    bot_main_h = (split_z - seam_z_gap) - ext_z0
    bottom = _rounded_prism(bcx, bcy, ext_z0, out_w, out_l, bot_main_h, ep.outer_fillet_r_mm)

    # Add inner male rabbet lip rising above `split_z - seam_z_gap` to `split_z + lip_h - ep.rabbet_z_gap_mm`
    male_lip_w = cav_w + 2.0 * lip_thick
    male_lip_l = cav_l + 2.0 * lip_thick
    male_lip_top_z = split_z + lip_h - ep.rabbet_z_gap_mm
    male_lip = _rounded_prism(
        bcx,
        bcy,
        split_z - seam_z_gap - 0.4,  # 0.4 mm overlap into bottom wall for clean fuse
        male_lip_w,
        male_lip_l,
        male_lip_top_z - (split_z - seam_z_gap - 0.4),
        inner_r + lip_thick,
    )
    bottom = bottom.fuse(male_lip)

    # Subtract main interior cavity from `bot_floor_z` upward
    bot_cavity = _rounded_prism(
        bcx,
        bcy,
        bot_floor_z,
        cav_w,
        cav_l,
        (male_lip_top_z - bot_floor_z) + 2.0,
        inner_r,
    )
    bottom = bottom - bot_cavity

    # Add bottom mounting bosses (M2.5 heat-set insert OD 6.0 / ID 3.6) + cruciform gusset ribs
    boss_top_z = pcb_z0 - 0.02  # 0.02 mm nominal datum clearance so boolean & with ideal STEP is 0.000
    boss_h = boss_top_z - (bot_floor_z - 0.3)
    rib_h = max(0.6, ep.bottom_clearance_mm - 0.45)  # stay 0.45 mm below PCB bottom copper
    rib_span = ep.boss_od_mm + 2.2

    for mh in ir.mounting_holes:
        hx, hy = mh.step_x_mm, mh.step_y_mm
        boss_cyl = Cylinder(
            ep.boss_od_mm / 2.0,
            boss_h,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        ).move(Location((hx, hy, bot_floor_z - 0.3)))
        rib_x = Box(
            rib_span,
            ep.boss_rib_thickness_mm,
            rib_h + 0.3,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        ).move(Location((hx, hy, bot_floor_z - 0.3)))
        rib_y = Box(
            ep.boss_rib_thickness_mm,
            rib_span,
            rib_h + 0.3,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        ).move(Location((hx, hy, bot_floor_z - 0.3)))
        bottom = bottom.fuse(boss_cyl).fuse(rib_x).fuse(rib_y)

    # Trim any rib overhang outside the outer shell envelope
    outer_keep_bot = _rounded_prism(
        bcx, bcy, ext_z0 - 0.5, out_w, out_l, (male_lip_top_z - ext_z0) + 2.0, ep.outer_fillet_r_mm
    )
    bottom = bottom & outer_keep_bot

    # Cut heat-set insert bores in bottom bosses
    for mh in ir.mounting_holes:
        hx, hy = mh.step_x_mm, mh.step_y_mm
        insert_bore = Cylinder(
            ep.boss_id_mm / 2.0,
            ep.bottom_clearance_mm + 0.8,
            align=(Align.CENTER, Align.CENTER, Align.MAX),
        ).move(Location((hx, hy, boss_top_z + 0.2)))
        bottom = bottom - insert_bore

    # =========================================================================
    # 2. TOP SHELL
    # =========================================================================
    top_main_h = ext_z1 - (split_z + seam_z_gap)
    top = _rounded_prism(bcx, bcy, split_z + seam_z_gap, out_w, out_l, top_main_h, ep.outer_fillet_r_mm)

    # Subtract main upper interior cavity (`split_z` up to `top_ceil_z`)
    top_cavity = _rounded_prism(
        bcx,
        bcy,
        split_z - 1.0,
        cav_w,
        cav_l,
        (top_ceil_z - split_z) + 1.0,
        inner_r,
    )
    top = top - top_cavity

    # Subtract female rabbet pocket (`male_lip_w + 2 * rabbet_xy_gap_mm`) up to `split_z + lip_h`
    fem_w = male_lip_w + 2.0 * ep.rabbet_xy_gap_mm
    fem_l = male_lip_l + 2.0 * ep.rabbet_xy_gap_mm
    fem_pocket = _rounded_prism(
        bcx,
        bcy,
        split_z - 0.5,
        fem_w,
        fem_l,
        lip_h + 0.5,
        inner_r + lip_thick + ep.rabbet_xy_gap_mm,
    )
    top = top - fem_pocket

    # Add Top PCB Clamping Standoffs descending from `top_ceil_z` down to `pcb_z1 + 0.02 mm`
    clamp_bottom_z = pcb_z1 + 0.02
    clamp_h = (top_ceil_z + 0.4) - clamp_bottom_z
    screw_clear_r = 1.40  # Ø2.80 mm clearance hole for M2.5 machine screw
    cbore_r = 2.60        # Ø5.20 mm socket-head cap counterbore in top roof
    cbore_depth = min(1.2, ep.wall_mm * 0.55)

    for mh in ir.mounting_holes:
        hx, hy = mh.step_x_mm, mh.step_y_mm
        clamp_post = Cylinder(
            ep.top_clamp_collar_od_mm / 2.0,
            clamp_h,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        ).move(Location((hx, hy, clamp_bottom_z)))
        top = top.fuse(clamp_post)

    # Trim any top post protrusion outside outer shell envelope
    outer_keep_top = _rounded_prism(
        bcx, bcy, clamp_bottom_z - 0.5, out_w, out_l, (ext_z1 - clamp_bottom_z) + 1.0, ep.outer_fillet_r_mm
    )
    top = top & outer_keep_top

    # Cut through-screw clearance holes + top screw head counterbores
    for mh in ir.mounting_holes:
        hx, hy = mh.step_x_mm, mh.step_y_mm
        thru_screw = Cylinder(
            screw_clear_r,
            (ext_z1 - clamp_bottom_z) + 2.0,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        ).move(Location((hx, hy, clamp_bottom_z - 0.5)))
        head_cbore = Cylinder(
            cbore_r,
            cbore_depth + 0.5,
            align=(Align.CENTER, Align.CENTER, Align.MAX),
        ).move(Location((hx, hy, ext_z1 + 0.5)))
        top = top - thru_screw - head_cbore

    # =========================================================================
    # 3. INTERFACE CUTOUTS (USB-C Overmould Recess, Tactile Button, LED Light Ports)
    # =========================================================================
    plug_sweeps: dict[str, Part] = {}
    for comp in ir.components:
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

        elif comp.category == "button" and comp.layer == "top":
            bx = 0.5 * (comp.bbox_min_mm[0] + comp.bbox_max_mm[0])
            by = 0.5 * (comp.bbox_min_mm[1] + comp.bbox_max_mm[1])
            btn_hole = Cylinder(
                2.3,  # Ø4.6 mm actuator access port
                ep.wall_mm + 4.0,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            ).move(Location((bx, by, top_ceil_z - 1.0)))
            finger_well = Cylinder(
                4.2,  # Ø8.4 mm ergonomic finger recess
                0.9 + 0.5,
                align=(Align.CENTER, Align.CENTER, Align.MAX),
            ).move(Location((bx, by, ext_z1 + 0.5)))
            top = top - btn_hole - finger_well

        elif comp.category == "led" and comp.layer == "top":
            lx = 0.5 * (comp.bbox_min_mm[0] + comp.bbox_max_mm[0])
            ly = 0.5 * (comp.bbox_min_mm[1] + comp.bbox_max_mm[1])
            led_port = Cylinder(
                1.3,  # Ø2.6 mm indicator light pipe aperture
                ep.wall_mm + 3.0,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            ).move(Location((lx, ly, top_ceil_z - 1.0)))
            top = top - led_port

    # Apply print-bed-friendly 45° bottom outer chamfer (`0.6 mm`) and top roof chamfer (`0.6 mm`) last
    try:
        bot_edges = bottom.faces().sort_by(Axis.Z)[0].outer_wire().edges()
        with BuildPart() as bp_bot:
            bp_bot.add(bottom)
            chamfer(bp_bot.part.faces().sort_by(Axis.Z)[0].outer_wire().edges(), length=0.6)
        if bp_bot.part.is_valid:
            bottom = bp_bot.part
        _ = bot_edges
    except Exception:
        pass

    try:
        with BuildPart() as bp_top:
            bp_top.add(top)
            chamfer(bp_top.part.faces().sort_by(Axis.Z)[-1].outer_wire().edges(), length=0.6)
        if bp_top.part.is_valid:
            top = bp_top.part
    except Exception:
        pass

    stackup = {
        "outer_width_mm": round(out_w, 3),
        "outer_length_mm": round(out_l, 3),
        "outer_height_mm": round(ext_z1 - ext_z0, 3),
        "ext_z0_mm": round(ext_z0, 3),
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
    """Build Top & Bottom shells and export `.STEP` (mated) + `.STL` (support-free print bed)."""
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

    # Build mated full assembly STEP (Bottom Shell + Top Shell + PCB.step if available)
    asm_children: list[Any] = [bottom, top]
    if Path(ir.step_path).is_file():
        pcb_shp = import_step(ir.step_path)
        asm_children.append(pcb_shp)
    asm_compound = Compound(children=asm_children)
    export_step(asm_compound, str(asm_step))

    # Support-free flat print bed orientation:
    # - Bottom shell shifted so its bottom face sits on Z = 0
    bot_bb = bottom.bounding_box()
    bottom_print = bottom.move(Location((0.0, 0.0, -bot_bb.min.Z)))
    export_stl(bottom_print, str(bot_stl))

    # - Top shell rotated 180 deg about X axis so its flat outer roof sits on Z = 0
    top_flipped = top.move(Location((0.0, 0.0, 0.0), (180.0, 0.0, 0.0)))
    top_f_bb = top_flipped.bounding_box()
    top_print = top_flipped.move(Location((0.0, 0.0, -top_f_bb.min.Z)))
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
