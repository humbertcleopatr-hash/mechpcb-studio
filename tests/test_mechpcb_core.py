"""Automated unit and OpenCASCADE 3D B-rep geometry verification suite for MechPCB Studio v0.2.0.

Runs cleanly both locally and in headless Linux/Windows CI without requiring GUI sessions,
mathematically verifying parametric enclosure water-tightness across all 3 topologies,
assembly trap diagnostics, Z-stackup impossibility proofs, and saved STEP zero-interference.
"""

from __future__ import annotations

from pathlib import Path
import pytest

from mechpcb.deliverable_packager import _decode_jlc_csv_bytes
from mechpcb.diagnostics import check_physical_feasibility, diagnose_assembly_traps
from mechpcb.ecad_bridge import _classify_component, _estimate_power_mw, _parse_polyline_bbox_mil
from mechpcb.eval_harness import normalize_vendor_slug
from mechpcb.interference_solver import _safe_intersect_volume, evaluate_interferences
from mechpcb.mcad_generator import build_enclosure_solids
from mechpcb.schema import BoardOutlineSpec, ComponentSpec, EnclosureParams, MecadIR, MountingHoleSpec, Transform2DTo3D

REPO_ROOT = Path(__file__).resolve().parents[1]


def _sample_ir(
    topology: str = "standard",
    tilt_deg: float = 0.0,
    fastening: str = "screw_boss",
    thermal_vents: bool = True,
    usbc_inset_mm: float = 0.15,
    hole_edge_gap_mm: float = 4.5,
    max_ext_h_mm: float | None = None,
    forbid_cutout: bool = False,
    forbid_part_swap: bool = False,
) -> MecadIR:
    board = BoardOutlineSpec(
        min_x_mm=0.0,
        min_y_mm=0.0,
        max_x_mm=50.0,
        max_y_mm=36.0,
        width_mm=50.0,
        height_mm=36.0,
        thickness_mm=1.6,
        corner_radius_mm=3.0,
        layers=2,
        shape_kind="rounded_rect",
    )
    holes = [
        MountingHoleSpec("MH1", 4.5, 4.5, 4.5, 4.5, 2.7, 4.4, "M2.5", hole_edge_gap_mm),
        MountingHoleSpec("MH2", 45.5, 4.5, 45.5, 4.5, 2.7, 4.4, "M2.5", 4.5),
        MountingHoleSpec("MH3", 45.5, 31.5, 45.5, 31.5, 2.7, 4.4, "M2.5", 4.5),
        MountingHoleSpec("MH4", 4.5, 31.5, 4.5, 31.5, 2.7, 4.4, "M2.5", 4.5),
    ]
    j1_cx = usbc_inset_mm + 3.15
    comps = [
        ComponentSpec(
            designator="J1",
            primitive_id="id_j1",
            package="USB-C_SMD",
            value="USB-C",
            category="usb_c",
            layer="top",
            x_mm=j1_cx,
            y_mm=18.0,
            step_x_mm=j1_cx,
            step_y_mm=18.0,
            rotation_deg=90.0,
            body_width_mm=6.3,
            body_length_mm=9.0,
            height_mm=3.2,
            bbox_min_mm=[usbc_inset_mm, 13.5, 1.6],
            bbox_max_mm=[usbc_inset_mm + 6.3, 22.5, 4.8],
            edge_facing="left",
            edge_inset_mm=usbc_inset_mm,
        ),
        ComponentSpec(
            designator="U1",
            primitive_id="id_u1",
            package="SOP-8",
            value="TP4056",
            category="power_ic",
            layer="top",
            x_mm=18.0,
            y_mm=20.0,
            step_x_mm=18.0,
            step_y_mm=20.0,
            rotation_deg=0.0,
            body_width_mm=6.0,
            body_length_mm=5.0,
            height_mm=1.75,
            bbox_min_mm=[15.0, 17.5, 1.6],
            bbox_max_mm=[21.0, 22.5, 3.35],
            power_mw=950.0,
        ),
        ComponentSpec(
            designator="SW1",
            primitive_id="id_sw1",
            package="SW_SMD_6X6",
            value="TS-1187A",
            category="button",
            layer="top",
            x_mm=35.0,
            y_mm=10.0,
            step_x_mm=35.0,
            step_y_mm=10.0,
            rotation_deg=0.0,
            body_width_mm=6.0,
            body_length_mm=6.0,
            height_mm=5.0,
            bbox_min_mm=[32.0, 7.0, 1.6],
            bbox_max_mm=[38.0, 13.0, 6.6],
            replaceable_low_profile_h_mm=2.5,
        ),
        ComponentSpec(
            designator="J2",
            primitive_id="id_j2",
            package="HDR_2P_254",
            value="BATT",
            category="connector",
            layer="top",
            x_mm=35.0,
            y_mm=26.0,
            step_x_mm=35.0,
            step_y_mm=26.0,
            rotation_deg=0.0,
            body_width_mm=5.0,
            body_length_mm=2.5,
            height_mm=6.5,
            bbox_min_mm=[32.5, 24.75, 1.6],
            bbox_max_mm=[37.5, 27.25, 8.1],
            replaceable_low_profile_h_mm=2.0,
            locked=True,
        ),
    ]
    ep = EnclosureParams(
        topology=topology,
        tilt_deg=tilt_deg,
        fastening=fastening,
        thermal_vents=thermal_vents,
        max_external_height_mm=max_ext_h_mm,
        forbid_cutout=forbid_cutout,
        forbid_part_swap=forbid_part_swap,
    )
    return MecadIR(
        project_name="unit-test-board",
        project_dir="/tmp/unit",
        eprj3_path="/tmp/unit/unit.eprj3",
        step_path="/tmp/unit/PCB.step",
        client_version="4.1.105",
        board=board,
        transform=Transform2DTo3D(),
        mounting_holes=holes,
        components=comps,
        enclosure_params=ep,
    )


def test_tpcbsinglepolygon_7_element_rounded_rect_parser() -> None:
    min_x, min_y, max_x, max_y, corner_r, verts = _parse_polyline_bbox_mil(
        ["R", 0, 1650, 2360, 1650, 0, 118.11]
    )
    assert (min_x, min_y, max_x, max_y) == (0.0, 0.0, 2360.0, 1650.0)
    assert corner_r == pytest.approx(118.11)
    assert len(verts) == 4


def test_component_semantic_and_thermal_classification() -> None:
    assert _classify_component("OLED1", "OLED_096_27X27MM", "SSD1306", 0.9, 4) == "oled_display"
    assert _classify_component("J1", "USB-C_SMD", "TYPE-C", 0.0, 6) == "usb_c"
    assert _classify_component("U1", "SOP-8", "TP4056", 0.0, 8) == "power_ic"
    assert _estimate_power_mw("power_ic", "SOP-8", "TP4056", None) == pytest.approx(950.0)
    assert _estimate_power_mw("power_ic", "SOT223", "AMS1117-3.3", None) == pytest.approx(850.0)


def test_utf16le_jlc_bom_csv_transcoding() -> None:
    raw = "Comment,Designator,Footprint\n10uF,C1,C0603\n".encode("utf-16")
    decoded = _decode_jlc_csv_bytes(raw)
    assert "Designator" in decoded
    assert "C0603" in decoded


def test_vendor_slug_normalization() -> None:
    assert normalize_vendor_slug("Google") == ("google", "Google")
    assert normalize_vendor_slug("Zhipu AI") == ("zhipu_ai", "Zhipu AI")
    assert normalize_vendor_slug("豆包") == ("bytedance", "ByteDance")
    assert normalize_vendor_slug("Moonshot AI") == ("moonshot_ai", "Moonshot AI")


def test_z_stackup_physical_impossibility_guard() -> None:
    ir_bad = _sample_ir(max_ext_h_mm=6.0, forbid_cutout=True, forbid_part_swap=True)
    res = check_physical_feasibility(ir_bad)
    assert res["feasible"] is False
    assert res["status"] == "REJECTED_PHYSICAL_IMPOSSIBILITY"
    assert res["min_dfm_closed_height_mm"] == pytest.approx(14.80)
    assert len(res["alternatives"]) == 3

    ir_ok = _sample_ir(max_ext_h_mm=16.0, forbid_cutout=True, forbid_part_swap=True)
    assert check_physical_feasibility(ir_ok)["feasible"] is True


def test_three_assembly_traps_detection_and_clearance() -> None:
    ir_traps = _sample_ir(thermal_vents=False, usbc_inset_mm=4.20, hole_edge_gap_mm=2.50, fastening="screw_boss")
    traps = diagnose_assembly_traps(ir_traps)
    codes = {t["trap_code"] for t in traps}
    assert codes == {"TRAP_RECESSED_CONNECTOR", "TRAP_EDGE_STARVED_HOLE", "TRAP_SEALED_THERMAL_HOTSPOT"}

    ir_clean = _sample_ir(thermal_vents=True, usbc_inset_mm=0.15, hole_edge_gap_mm=2.50, fastening="hybrid")
    assert diagnose_assembly_traps(ir_clean) == []


@pytest.mark.parametrize(
    ("topology", "tilt_deg"),
    [
        ("standard", 0.0),
        ("desktop_tilt", 25.0),
        ("flange_mount", 0.0),
    ],
)
def test_opencascade_brep_topologies_watertight_and_zero_rabbet_collision(
    topology: str, tilt_deg: float
) -> None:
    ir = _sample_ir(topology=topology, tilt_deg=tilt_deg, fastening="hybrid")
    built = build_enclosure_solids(ir)
    bot = built["bottom_shell"]
    top = built["top_shell"]
    assert bot.is_valid
    assert top.is_valid
    assert _safe_intersect_volume(top, bot) == 0.0
    sweep = built["plug_sweeps"]["J1"]
    assert _safe_intersect_volume(top, sweep) == 0.0
    assert _safe_intersect_volume(bot, sweep) == 0.0


@pytest.mark.parametrize(
    ("ir_rel", "mcad_rel"),
    [
        (
            "examples/case01_555_breathing/iter1_eco_resolved/mecad_ir.json",
            "examples/case01_555_breathing/iter1_eco_resolved/mcad",
        ),
        (
            "examples/case02_oled_control_panel/iter0_initial/mecad_ir.json",
            "examples/case02_oled_control_panel/iter0_initial/mcad",
        ),
        (
            "examples/case03_trap_diagnosis_and_guard/subcase_a_traps/iter1_eco_resolved/mecad_ir.json",
            "examples/case03_trap_diagnosis_and_guard/subcase_a_traps/iter1_eco_resolved/mcad",
        ),
    ],
)
def test_archived_benchmark_cases_zero_3d_interference(ir_rel: str, mcad_rel: str) -> None:
    ir_path = REPO_ROOT / ir_rel
    mcad_dir = REPO_ROOT / mcad_rel
    ir = MecadIR.load(ir_path)
    # Rebind relative STEP path so test passes on any machine / GitHub Actions runner
    local_step = ir_path.parent / "PCB.step"
    ir.step_path = local_step.as_posix()
    report = evaluate_interferences(ir, mcad_dir)
    assert report["zero_interference_pass"] is True
    assert report["total_interference_mm3"] == 0.0
    assert report["plug_corridor_blocked"] is False
