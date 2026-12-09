"""OpenCASCADE B-rep to offline WebGL2 3D CAD mesh bundle exporter (`webgl_exporter`).

Tessellates verified OpenCASCADE enclosure solids, conformal FR-4 PCB substrates,
categorized 3D component envelopes, external USB-C cable overmould sweep corridors,
and exact boolean collision volumes (`shell & part` / `shell & plug_sweep`) into a
zero-CORS, offline-ready JavaScript bundle (`docs/mechpcb_3d_meshes.js`) consumed by
`docs/MECHPCB_DASHBOARD.html`.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
import struct
from typing import Any

from build123d import Align, Box, Compound, Cylinder, Location, import_step

from mechpcb.mcad_generator import _conformal_prism, build_enclosure_solids
from mechpcb.schema import MecadIR


def _pack_mesh_buffers(
    coords_xyz: list[float],
    tri_indices: list[int],
) -> dict[str, Any]:
    """Encode flat XYZ float32 coordinates and triangle vertex indices as compact Base64."""
    v_count = len(coords_xyz) // 3
    t_count = len(tri_indices) // 3
    if v_count == 0 or t_count == 0:
        return {"v_count": 0, "t_count": 0, "pos_b64": "", "idx_b64": "", "idx_type": "u16"}

    pos_bytes = struct.pack(f"<{len(coords_xyz)}f", *coords_xyz)
    if v_count <= 65535:
        idx_bytes = struct.pack(f"<{len(tri_indices)}H", *tri_indices)
        idx_type = "u16"
    else:
        idx_bytes = struct.pack(f"<{len(tri_indices)}I", *tri_indices)
        idx_type = "u32"

    return {
        "v_count": v_count,
        "t_count": t_count,
        "pos_b64": base64.b64encode(pos_bytes).decode("ascii"),
        "idx_b64": base64.b64encode(idx_bytes).decode("ascii"),
        "idx_type": idx_type,
    }


def tessellate_brep_shape(
    shape: Any,
    tolerance: float = 0.14,
    angular_tolerance: float = 0.32,
) -> dict[str, Any]:
    """Tessellate an OpenCASCADE / `build123d` Shape (or list of Shapes) into indexed buffers."""
    coords: list[float] = []
    indices: list[int] = []
    if shape is None:
        return _pack_mesh_buffers(coords, indices)

    solids = list(shape.solids()) if hasattr(shape, "solids") else [shape]
    if not solids:
        return _pack_mesh_buffers(coords, indices)

    target = solids[0] if len(solids) == 1 else Compound(children=solids)
    verts, tris = target.tessellate(tolerance, angular_tolerance=angular_tolerance)
    for v in verts:
        coords.extend((round(float(v.X), 4), round(float(v.Y), 4), round(float(v.Z), 4)))
    for i0, i1, i2 in tris:
        indices.extend((int(i0), int(i1), int(i2)))
    return _pack_mesh_buffers(coords, indices)


def _append_aabb_to_buffers(
    coords: list[float],
    indices: list[int],
    bmin: list[float],
    bmax: list[float],
) -> None:
    """Append an axis-aligned 3D component bounding box (8 vertices, 12 CCW triangles) in O(1)."""
    x0, y0, z0 = float(bmin[0]), float(bmin[1]), float(bmin[2])
    x1, y1, z1 = float(bmax[0]), float(bmax[1]), float(bmax[2])
    if x1 - x0 < 0.05 or y1 - y0 < 0.05 or z1 - z0 < 0.05:
        return
    base = len(coords) // 3
    corners = (
        (x0, y0, z0),
        (x1, y0, z0),
        (x1, y1, z0),
        (x0, y1, z0),
        (x0, y0, z1),
        (x1, y0, z1),
        (x1, y1, z1),
        (x0, y1, z1),
    )
    for cx, cy, cz in corners:
        coords.extend((cx, cy, cz))
    box_tris = (
        (0, 2, 1), (0, 3, 2),  # -Z bottom
        (4, 5, 6), (4, 6, 7),  # +Z top
        (0, 1, 5), (0, 5, 4),  # -Y front
        (2, 3, 7), (2, 7, 6),  # +Y rear
        (0, 4, 7), (0, 7, 3),  # -X left
        (1, 2, 6), (1, 6, 5),  # +X right
    )
    for a, b, c in box_tris:
        indices.extend((base + a, base + b, base + c))


def export_ir_scene_to_webgl(
    ir: MecadIR,
    mcad_dir: Path | None = None,
    highlight_collisions: bool = False,
    section_preset: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a complete multi-part WebGL 3D CAD scene dict from a `MecadIR`."""
    if mcad_dir and (mcad_dir / "enclosure_bottom.step").is_file() and (mcad_dir / "enclosure_top.step").is_file():
        bottom_shell = import_step(str(mcad_dir / "enclosure_bottom.step"))
        top_shell = import_step(str(mcad_dir / "enclosure_top.step"))
        built_aux = build_enclosure_solids(ir)
        plug_sweeps = built_aux["plug_sweeps"]
        stackup = built_aux["stackup"]
    else:
        built_aux = build_enclosure_solids(ir)
        bottom_shell = built_aux["bottom_shell"]
        top_shell = built_aux["top_shell"]
        plug_sweeps = built_aux["plug_sweeps"]
        stackup = built_aux["stackup"]

    bd = ir.board
    board_solid = _conformal_prism(
        bd, 0.0, ir.transform.pcb_bottom_z_mm, bd.thickness_mm, max(0.15, bd.corner_radius_mm)
    )
    for mh in ir.mounting_holes:
        hole_cyl = Cylinder(
            max(0.9, 0.5 * mh.drill_dia_mm),
            bd.thickness_mm + 1.0,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        ).move(Location((mh.step_x_mm, mh.step_y_mm, ir.transform.pcb_bottom_z_mm - 0.5)))
        board_solid = board_solid - hole_cyl

    # Categorize 3D components by realistic industrial material palette
    buckets: dict[str, tuple[list[float], list[int], list[float], str]] = {
        "comps_ic": ([], [], [0.16, 0.18, 0.22, 1.0], "芯片与功率器件 (IC/MCU/LDO)"),
        "comps_metal": ([], [], [0.78, 0.81, 0.86, 1.0], "金属接插件与按键开关 (USB-C/SW)"),
        "comps_passive": ([], [], [0.76, 0.58, 0.36, 1.0], "贴片阻容元件 (MLCC/R)"),
        "comps_display": ([], [], [0.10, 0.36, 0.68, 1.0], "屏幕与光学指示灯 (OLED/LED)"),
    }

    clash_solids: list[Any] = []
    for comp in ir.components:
        if comp.category in ("ic", "power_ic", "transistor"):
            b_key = "comps_ic"
        elif comp.category in ("usb_c", "connector", "button"):
            b_key = "comps_metal"
        elif comp.category in ("oled_display", "led"):
            b_key = "comps_display"
        else:
            b_key = "comps_passive"
        _append_aabb_to_buffers(buckets[b_key][0], buckets[b_key][1], comp.bbox_min_mm, comp.bbox_max_mm)

        if highlight_collisions:
            w = max(0.2, comp.bbox_max_mm[0] - comp.bbox_min_mm[0])
            l = max(0.2, comp.bbox_max_mm[1] - comp.bbox_min_mm[1])
            h = max(0.2, comp.bbox_max_mm[2] - comp.bbox_min_mm[2])
            c_box = Box(w, l, h, align=(Align.MIN, Align.MIN, Align.MIN)).move(
                Location((comp.bbox_min_mm[0], comp.bbox_min_mm[1], comp.bbox_min_mm[2]))
            )
            for sh in (top_shell, bottom_shell):
                bb_s = sh.bounding_box()
                if not (
                    comp.bbox_max_mm[0] <= bb_s.min.X
                    or bb_s.max.X <= comp.bbox_min_mm[0]
                    or comp.bbox_max_mm[1] <= bb_s.min.Y
                    or bb_s.max.Y <= comp.bbox_min_mm[1]
                    or comp.bbox_max_mm[2] <= bb_s.min.Z
                    or bb_s.max.Z <= comp.bbox_min_mm[2]
                ):
                    try:
                        inter = sh & c_box
                        if inter is not None:
                            for s_i in (list(inter.solids()) if hasattr(inter, "solids") else [inter]):
                                if hasattr(s_i, "volume") and float(s_i.volume) > 1e-4:
                                    clash_solids.append(s_i)
                    except Exception:
                        pass

    sweep_list = list(plug_sweeps.values())
    if highlight_collisions and sweep_list:
        for sw in sweep_list:
            for sh in (top_shell, bottom_shell, board_solid):
                try:
                    inter = sh & sw
                    if inter is not None:
                        for s_i in (list(inter.solids()) if hasattr(inter, "solids") else [inter]):
                            if hasattr(s_i, "volume") and float(s_i.volume) > 1e-4:
                                clash_solids.append(s_i)
                except Exception:
                    pass

    bot_bb = bottom_shell.bounding_box()
    top_bb = top_shell.bounding_box()
    bbox_min = [
        round(min(bot_bb.min.X, top_bb.min.X), 3),
        round(min(bot_bb.min.Y, top_bb.min.Y), 3),
        round(min(bot_bb.min.Z, top_bb.min.Z), 3),
    ]
    bbox_max = [
        round(max(bot_bb.max.X, top_bb.max.X), 3),
        round(max(bot_bb.max.Y, top_bb.max.Y), 3),
        round(max(bot_bb.max.Z, top_bb.max.Z), 3),
    ]

    parts: list[dict[str, Any]] = [
        {
            "id": "bottom_shell",
            "label": "3D 下壳实体 (Bottom Shell)",
            "role": "bottom_shell",
            "explode_z": -1.0,
            "color": [0.22, 0.56, 0.72, 1.0],
            "mesh": tessellate_brep_shape(bottom_shell),
        },
        {
            "id": "pcb_substrate",
            "label": "嘉立创 FR-4 PCB 基板",
            "role": "pcb",
            "explode_z": 0.0,
            "color": [0.11, 0.52, 0.31, 1.0] if bd.layers <= 2 else [0.32, 0.22, 0.58, 1.0],
            "mesh": tessellate_brep_shape(board_solid),
        },
    ]

    for b_key, (b_coords, b_idx, b_col, b_label) in buckets.items():
        if b_coords:
            parts.append(
                {
                    "id": b_key,
                    "label": b_label,
                    "role": "components",
                    "explode_z": 0.0,
                    "color": b_col,
                    "mesh": _pack_mesh_buffers(b_coords, b_idx),
                }
            )

    parts.append(
        {
            "id": "top_shell",
            "label": "3D 上壳实体 (Top Shell)",
            "role": "top_shell",
            "explode_z": 1.0,
            "color": [0.76, 0.54, 0.84, 1.0],
            "mesh": tessellate_brep_shape(top_shell),
        }
    )

    if sweep_list:
        parts.append(
            {
                "id": "plug_sweep",
                "label": "Type-C 外部线材胶壳拔插扫掠通道 (12.8×7.0mm)",
                "role": "plug_sweep",
                "explode_z": 0.0,
                "color": [0.22, 0.85, 0.95, 0.42],
                "default_hidden": not highlight_collisions,
                "mesh": tessellate_brep_shape(Compound(children=sweep_list)),
            }
        )

    if clash_solids:
        parts.append(
            {
                "id": "clash_volume",
                "label": "OpenCASCADE 精确布尔穿模干涉实体 (Collision Volume)",
                "role": "clash",
                "explode_z": 0.0,
                "color": [0.98, 0.16, 0.20, 1.0],
                "mesh": tessellate_brep_shape(Compound(children=clash_solids), tolerance=0.06),
            }
        )

    return {
        "project_name": ir.project_name,
        "topology": stackup.get("topology", ir.enclosure_params.topology),
        "tilt_deg": stackup.get("tilt_deg", ir.enclosure_params.tilt_deg),
        "component_count": len(ir.components),
        "layers": bd.layers,
        "bbox_min": bbox_min,
        "bbox_max": bbox_max,
        "has_clash": len(clash_solids) > 0,
        "section_preset": section_preset,
        "parts": parts,
    }


def build_dashboard_mesh_bundle(
    repo_root: str | Path | None = None,
    out_js_path: str | Path | None = None,
) -> dict[str, Any]:
    """Tessellate all benchmark & OSHWHub showcase scenes into `docs/mechpcb_3d_meshes.js`."""
    root = Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[2]
    out_p = Path(out_js_path).resolve() if out_js_path else (root / "docs" / "mechpcb_3d_meshes.js")
    out_p.parent.mkdir(parents=True, exist_ok=True)

    ex = root / "examples"
    ir_c1_0 = MecadIR.load(ex / "case01_555_breathing" / "iter0_initial" / "mecad_ir.json")
    mh3 = next((m for m in ir_c1_0.mounting_holes if m.id == "MH3"), None)
    mh3_y = mh3.step_y_mm if mh3 else 31.0

    scene_specs = [
        (
            "case02",
            ex / "case02_oled_control_panel" / "iter0_initial" / "mecad_ir.json",
            ex / "case02_oled_control_panel" / "iter0_initial" / "mcad",
            False,
            {"axis": "x", "coord_mm": 30.0, "label": "过 OLED 视窗与 25° 倾角底座纵剖"},
        ),
        (
            "case01_before",
            ex / "case01_555_breathing" / "iter0_initial" / "mecad_ir.json",
            ex / "case01_555_breathing" / "iter0_initial" / "mcad",
            True,
            {"axis": "y", "coord_mm": round(mh3_y, 2), "label": "过 MH3 螺柱与 C2 穿模点剖切"},
        ),
        (
            "case01_after",
            ex / "case01_555_breathing" / "iter1_eco_resolved" / "mecad_ir.json",
            ex / "case01_555_breathing" / "iter1_eco_resolved" / "mcad",
            False,
            {"axis": "y", "coord_mm": round(mh3_y, 2), "label": "过 MH3 螺柱改板后净空剖切"},
        ),
        (
            "case03a_before",
            ex / "case03_trap_diagnosis_and_guard" / "subcase_a_traps" / "iter0_initial" / "mecad_ir.json",
            ex / "case03_trap_diagnosis_and_guard" / "subcase_a_traps" / "iter0_initial" / "mcad",
            True,
            {"axis": "y", "coord_mm": 18.0, "label": "过内缩 J1 Type-C 插头穿墙阻挡剖面"},
        ),
        (
            "case03a_after",
            ex / "case03_trap_diagnosis_and_guard" / "subcase_a_traps" / "iter1_eco_resolved" / "mecad_ir.json",
            ex / "case03_trap_diagnosis_and_guard" / "subcase_a_traps" / "iter1_eco_resolved" / "mcad",
            False,
            {"axis": "y", "coord_mm": 18.0, "label": "过推至板边后 J1 Type-C 沉台畅通剖面"},
        ),
        (
            "oshw_badge",
            ex / "oshwhub_real_world_showcase" / "prompt-badge-4layer" / "mecad_ir.json",
            ex / "oshwhub_real_world_showcase" / "prompt-badge-4layer" / "mcad",
            False,
            {"axis": "y", "coord_mm": 24.5, "label": "过 4 层 295 器件 LED 点阵大视窗剖切"},
        ),
        (
            "oshw_minekey",
            ex / "oshwhub_real_world_showcase" / "minekey-keypad" / "mecad_ir.json",
            ex / "oshwhub_real_world_showcase" / "minekey-keypad" / "mcad",
            False,
            {"axis": "x", "coord_mm": 28.0, "label": "过 18° 倾角凯华热插拔机械轴孔剖切"},
        ),
    ]

    scenes: dict[str, Any] = {}
    total_tris = 0
    for key, ir_p, mcad_p, hi_clash, preset in scene_specs:
        ir = MecadIR.load(ir_p)
        sc = export_ir_scene_to_webgl(ir, mcad_p, highlight_collisions=hi_clash, section_preset=preset)
        scenes[key] = sc
        total_tris += sum(p["mesh"]["t_count"] for p in sc["parts"])

    js_payload = (
        "// Auto-generated by `uv run mechpcb build-dashboard` from OpenCASCADE B-rep solids.\n"
        "window.MECHPCB_3D_SCENES = "
        + json.dumps(scenes, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )
    out_p.write_text(js_payload, encoding="utf-8", newline="\n")
    return {
        "bundle_path": out_p.as_posix(),
        "bundle_size_kb": round(out_p.stat().st_size / 1024.0, 1),
        "scene_count": len(scenes),
        "total_triangles": total_tris,
    }
