"""Automated unit and OpenCASCADE 3D B-rep geometry verification suite for MechPCB Studio v0.2.0.

Runs cleanly both locally and in headless Linux/Windows CI without requiring GUI sessions,
mathematically verifying parametric enclosure water-tightness across all 3 topologies,
assembly trap diagnostics, Z-stackup impossibility proofs, and saved STEP zero-interference.
"""

from __future__ import annotations

from pathlib import Path
import io
import json
import subprocess
import zipfile
import pytest
from build123d import Align, Box, Location

from mechpcb.deliverable_packager import (
    _decode_jlc_csv_bytes,
    evaluate_jlc_ecosystem_readiness,
    export_jlc_acrylic_front_panel,
    synthesize_native_shell_records_into_epcb2,
)
from mechpcb.diagnostics import check_physical_feasibility, diagnose_assembly_traps
from mechpcb.ecad_bridge import (
    _classify_component,
    _detect_connector_subtype,
    _estimate_power_mw,
    _extract_lcsc_part_code,
    _parse_polyline_bbox_mil,
    _transform_fp_bbox_mil,
)
from mechpcb.epro2_importer import resolve_project_to_ascii_eprj3, unpack_epro2_to_eprj3
from mechpcb.eval_harness import normalize_vendor_slug
from mechpcb.interference_solver import _propose_escape_vector, _safe_intersect_volume, evaluate_interferences
from mechpcb.mcad_generator import (
    CONNECTOR_CUTOUT_PROFILES,
    build_enclosure_solids,
    estimate_sanweihou_print_cost,
    generate_enclosure,
    is_keyswitch_socket,
)
from mechpcb.mcp_server import _read_next_message, _write_message, build_mcp_client_config, handle_jsonrpc_message
from mechpcb.schema import BoardOutlineSpec, ComponentSpec, EnclosureParams, MecadIR, MountingHoleSpec, Transform2DTo3D
from mechpcb.webgl_exporter import export_ir_scene_to_webgl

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
    assert ir.transform.rms_error_mm < 0.05
    # Rebind relative STEP path so test passes on any machine / GitHub Actions runner
    local_step = ir_path.parent / "PCB.step"
    ir.step_path = local_step.as_posix()
    report = evaluate_interferences(ir, mcad_dir)
    assert report["zero_interference_pass"] is True
    assert report["total_interference_mm3"] == 0.0
    assert report["plug_corridor_blocked"] is False


def test_asymmetric_rotated_footprint_transform_and_keyswitch_detection() -> None:
    # Pin-1 at (0,0), asymmetric module extending [0, 400] x [0, 200] mil rotated 90 deg CCW -> [-200, 0] x [0, 400]
    rcx, rcy, sx, sy = _transform_fp_bbox_mil(0.0, 0.0, 400.0, 200.0, 90.0)
    assert rcx == pytest.approx(-100.0, abs=1e-3)
    assert rcy == pytest.approx(200.0, abs=1e-3)
    assert sx == pytest.approx(200.0, abs=1e-3)
    assert sy == pytest.approx(400.0, abs=1e-3)

    mx_comp = ComponentSpec(
        designator="KEY1",
        primitive_id="id_k1",
        package="KEY-SMD_轴座-凯华热插拔",
        value="Kailh_Hotswap",
        category="button",
        layer="top",
        x_mm=25.0,
        y_mm=18.0,
        step_x_mm=25.0,
        step_y_mm=18.0,
        rotation_deg=0.0,
        body_width_mm=15.0,
        body_length_mm=15.0,
        height_mm=5.0,
        bbox_min_mm=[17.5, 10.5, 1.6],
        bbox_max_mm=[32.5, 25.5, 6.6],
    )
    assert is_keyswitch_socket(mx_comp) is True


def test_tight_max_height_skylight_cutout_zero_interference() -> None:
    # 12.2mm target height (< 14.80mm closed DFM floor), cutouts allowed -> auto-cuts skylight over 6.5mm J2
    ir = _sample_ir(max_ext_h_mm=12.2, forbid_cutout=False, forbid_part_swap=True)
    feas = check_physical_feasibility(ir)
    assert feas["feasible"] is True
    assert feas["status"] == "WARNING_TIGHT_STACKUP"

    built = build_enclosure_solids(ir)
    assert built["stackup"]["skylight_cutouts"] >= 1
    top_shell = built["top_shell"]
    assert top_shell.is_valid
    j2 = next(c for c in ir.components if c.designator == "J2")
    j2_box = Box(
        j2.bbox_max_mm[0] - j2.bbox_min_mm[0],
        j2.bbox_max_mm[1] - j2.bbox_min_mm[1],
        j2.bbox_max_mm[2] - j2.bbox_min_mm[2],
        align=(Align.MIN, Align.MIN, Align.MIN),
    ).move(Location((j2.bbox_min_mm[0], j2.bbox_min_mm[1], j2.bbox_min_mm[2])))
    assert _safe_intersect_volume(top_shell, j2_box) == 0.0


def test_tight_max_height_forbid_cutout_proposes_lcsc_low_profile_swap(tmp_path: Path) -> None:
    # Unlock J2 & SW1, require sealed top shell (`forbid_cutout=True`) at 10.5mm height (`forbid_part_swap=False`)
    ir = _sample_ir(max_ext_h_mm=10.5, forbid_cutout=True, forbid_part_swap=False)
    for c in ir.components:
        if c.designator == "J2":
            c.locked = False
    feas = check_physical_feasibility(ir)
    assert feas["feasible"] is True

    mcad_dir = tmp_path / "mcad_iter0"
    generate_enclosure(ir, mcad_dir)
    rep = evaluate_interferences(ir, mcad_dir)
    swap_actions = {
        cc["designator"]: cc for cc in rep["colliding_components"] if cc.get("remediation_action") == "pcb_low_profile_part_swap"
    }
    assert "J2" in swap_actions
    assert swap_actions["J2"]["recommended_low_profile_swap"]["swap_lcsc_part"] == "C2939390"
    assert swap_actions["J2"]["recommended_low_profile_swap"]["swap_height_mm"] == pytest.approx(2.0)


def test_mcad_boss_dcut_fallback_clears_locked_corner_collision() -> None:
    ir = _sample_ir()
    # Inject a locked corner capacitor overlapping MH3 (45.5, 31.5) top clamp collar
    c_lock = ComponentSpec(
        designator="C_LOCK",
        primitive_id="id_clock",
        package="C0805",
        value="10uF",
        category="capacitor",
        layer="top",
        x_mm=43.2,
        y_mm=31.5,
        step_x_mm=43.2,
        step_y_mm=31.5,
        rotation_deg=0.0,
        body_width_mm=2.2,
        body_length_mm=1.4,
        height_mm=1.25,
        bbox_min_mm=[42.1, 30.8, 1.6],
        bbox_max_mm=[44.3, 32.2, 2.85],
        locked=True,
    )
    ir.components.append(c_lock)
    c_box = Box(2.2, 1.4, 1.25, align=(Align.MIN, Align.MIN, Align.MIN)).move(Location((42.1, 30.8, 1.6)))

    built_before = build_enclosure_solids(ir)
    assert _safe_intersect_volume(built_before["top_shell"], c_box) > 0.1

    ir.enclosure_params.boss_dcut_keepout_targets = ["C_LOCK"]
    built_after = build_enclosure_solids(ir)
    assert built_after["top_shell"].is_valid
    assert built_after["bottom_shell"].is_valid
    assert built_after["stackup"]["boss_dcut_reliefs"] == 1
    assert _safe_intersect_volume(built_after["top_shell"], c_box) == 0.0


def test_native_epcb2_3d_shell_primitive_synthesis_and_pipe_invariant(tmp_path: Path) -> None:
    ir = _sample_ir(topology="flange_mount")
    mcad_dir = tmp_path / "mcad"
    manifest = generate_enclosure(ir, mcad_dir)

    epcb2 = tmp_path / "PCB1.epcb2"
    seed_lines = [
        '{"type":"DOCHEAD","docType":"PCB","version":"2"}||{"canvas":{}}|',
        '{"type":"POLY","ticket":12,"id":"e1"}||{"layerId":11,"path":[["R",0,1417.32,1968.5,1417.32,0,118.11]]}',
    ]
    epcb2.write_text("\n".join(seed_lines), encoding="utf-8")

    meta1 = synthesize_native_shell_records_into_epcb2(epcb2, ir, manifest)
    assert meta1["synthesized_shell_primitives"] >= 14
    out_lines1 = epcb2.read_text(encoding="utf-8").splitlines()
    # Every line except the very last line must end with `|`
    assert all(ln.endswith("|") for ln in out_lines1[:-1])
    assert not out_lines1[-1].endswith("|")

    rec_types = {json.loads(ln.split("||")[0])["type"] for ln in out_lines1}
    assert {"SHELL", "BOSS", "CREASE", "SHELL_ENTITY"}.issubset(rec_types)

    # Idempotency check: re-running replaces previous shell records without growing line count
    meta2 = synthesize_native_shell_records_into_epcb2(epcb2, ir, manifest)
    out_lines2 = epcb2.read_text(encoding="utf-8").splitlines()
    assert len(out_lines2) == len(out_lines1)
    assert meta2["shell_record_id"] == meta1["shell_record_id"]


@pytest.mark.parametrize(
    "slug",
    [
        "prompt-badge-4layer",
        "minekey-keypad",
        "focus-bar-timer",
        "buddy-esp32c3",
    ],
)
def test_oshwhub_real_world_showcase_zero_3d_interference(slug: str) -> None:
    case_dir = REPO_ROOT / "examples" / "oshwhub_real_world_showcase" / slug
    ir = MecadIR.load(case_dir / "mecad_ir.json")
    ir.step_path = (case_dir / "PCB.step").as_posix()
    report = evaluate_interferences(ir, case_dir / "mcad")
    assert report["zero_interference_pass"] is True
    assert report["total_interference_mm3"] == 0.0
    assert report["plug_corridor_blocked"] is False


def test_sanweihou_3d_printing_mass_and_cost_estimator() -> None:
    est = estimate_sanweihou_print_cost(12500.0, 9800.0)
    assert est["total_volume_cm3"] == pytest.approx(22.30)
    assert est["sla_9600_resin_mass_g"] == pytest.approx(26.31)
    assert est["sls_pa12_nylon_mass_g"] == pytest.approx(22.52)
    assert est["estimated_sla_cost_cny"] >= 10.0


def test_mcp_server_jsonrpc_lifecycle_and_diagnostics_tool(tmp_path: Path) -> None:
    init_resp = handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}
    )
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "mechpcb-studio"
    assert "tools" in init_resp["result"]["capabilities"]

    # Notifications without `id` must return None
    assert handle_jsonrpc_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    list_resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp is not None
    tool_names = {t["name"] for t in list_resp["result"]["tools"]}
    assert {
        "mechpcb_doctor",
        "mechpcb_import_epro2",
        "mechpcb_extract_ir",
        "mechpcb_diagnose_feasibility_and_traps",
        "mechpcb_generate_enclosure",
        "mechpcb_check_3d_collision",
        "mechpcb_apply_surgical_eco",
        "mechpcb_pack_and_backfill",
        "mechpcb_export_front_panel",
        "mechpcb_run_closed_loop_pipeline",
    } == tool_names

    # Test real MCP tool execution on `mechpcb_diagnose_feasibility_and_traps`
    ir = _sample_ir(thermal_vents=False, usbc_inset_mm=4.20)
    ir_file = tmp_path / "sample_ir.json"
    ir.save(ir_file)

    call_resp = handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "mechpcb_diagnose_feasibility_and_traps",
                "arguments": {
                    "ir_path": ir_file.as_posix(),
                    "max_external_height_mm": 6.0,
                    "forbid_cutout": True,
                    "forbid_part_swap": True,
                },
            },
        }
    )
    assert call_resp is not None
    assert call_resp["result"]["isError"] is False
    parsed = json.loads(call_resp["result"]["content"][0]["text"])
    assert parsed["ok"] is True
    assert parsed["feasibility"]["feasible"] is False
    assert parsed["feasibility"]["status"] == "REJECTED_PHYSICAL_IMPOSSIBILITY"
    assert parsed["trap_count"] >= 2

    cfg = build_mcp_client_config(REPO_ROOT)
    assert "mechpcb-studio" in cfg["mcpServers"]


def test_mcp_stdio_newline_and_content_length_framing() -> None:
    buf = io.BytesIO()
    sample = {"jsonrpc": "2.0", "id": 7, "result": {"ok": True}}
    _write_message(buf, sample, framed=False)
    _write_message(buf, sample, framed=True)
    buf.seek(0)

    msg1, f1 = _read_next_message(buf)
    msg2, f2 = _read_next_message(buf)
    msg3, _ = _read_next_message(buf)
    assert (msg1, f1) == (sample, False)
    assert (msg2, f2) == (sample, True)
    assert msg3 is None


def test_webgl_exporter_tessellates_brep_and_collision_volumes() -> None:
    ir_clash = MecadIR.load(REPO_ROOT / "examples/case01_555_breathing/iter0_initial/mecad_ir.json")
    mcad_0 = REPO_ROOT / "examples/case01_555_breathing/iter0_initial/mcad"
    sc_before = export_ir_scene_to_webgl(ir_clash, mcad_0, highlight_collisions=True)
    assert sc_before["has_clash"] is True
    roles_before = {p["role"] for p in sc_before["parts"]}
    assert {"bottom_shell", "top_shell", "pcb", "components", "plug_sweep", "clash"}.issubset(roles_before)

    ir_clean = MecadIR.load(REPO_ROOT / "examples/case01_555_breathing/iter1_eco_resolved/mecad_ir.json")
    mcad_1 = REPO_ROOT / "examples/case01_555_breathing/iter1_eco_resolved/mcad"
    sc_after = export_ir_scene_to_webgl(ir_clean, mcad_1, highlight_collisions=True)
    assert sc_after["has_clash"] is False
    assert "clash" not in {p["role"] for p in sc_after["parts"]}


def test_epro2_chinese_spaced_path_lossless_unpack_and_lf_normalization(tmp_path: Path) -> None:
    cn_dir = tmp_path / "立创开源 中文工程 V1"
    cn_dir.mkdir(parents=True, exist_ok=True)
    epro2_file = cn_dir / "智能温控面板 V0.4.epro2"

    epru_stream = "\r\n".join(
        [
            '{"type":"DOCHEAD","ticket":1}||{"docType":"BOARD","client":"1f0f511a4641034c","uuid":"b1ace96648894616"}|',
            '{"type":"META","id":"META","ticket":2}||{"title":"Board1"}|',
            '{"type":"DOCHEAD","ticket":3}||{"docType":"SCH","client":"1f0f511a4641034c","uuid":"a1ace96648894616"}|',
            '{"type":"META","id":"META","ticket":4}||{"title":"Schematic1","board":"b1ace96648894616"}|',
            '{"type":"DOCHEAD","ticket":5}||{"docType":"SCH_PAGE","client":"1f0f511a4641034c","uuid":"81ace96648894616"}|',
            '{"type":"META","id":"META","ticket":6}||{"title":"P1","schematic":"a1ace96648894616"}|',
            '{"type":"CANVAS","id":"CANVAS","ticket":7}||{"originX":0,"originY":0}|',
            '{"type":"DOCHEAD","ticket":8}||{"docType":"PCB","client":"1f0f511a4641034c","uuid":"91ace96648894616"}|',
            '{"type":"META","id":"META","ticket":9}||{"title":"PCB1","board":"b1ace96648894616"}|',
            '{"type":"POLY","id":"16b7c4a1e9d2b6f8","ticket":10}||{"layerId":11,"path":[["CIRCLE",1000,1000,800]]}',
        ]
    )
    with zipfile.ZipFile(epro2_file, "w") as zf:
        zf.writestr("project.epru", epru_stream)

    out_ascii = tmp_path / "ascii_out"
    eprj3_path = unpack_epro2_to_eprj3(epro2_file, out_dir=out_ascii / "unpacked_proj")
    assert eprj3_path.is_file()
    assert all(ord(ch) < 128 and ch != " " for ch in eprj3_path.as_posix())

    epcb2_files = list((eprj3_path.parent / "pcb").glob("*.epcb2"))
    assert len(epcb2_files) == 1
    raw_epcb2 = epcb2_files[0].read_bytes()
    assert b"\r\n" not in raw_epcb2
    lines = raw_epcb2.decode("utf-8").split("\n")
    assert lines[0].endswith("|")
    assert not lines[-1].endswith("|")

    # Also test transparent resolution via `resolve_project_to_ascii_eprj3`
    auto_eprj3 = resolve_project_to_ascii_eprj3(epro2_file, cache_root=out_ascii / "cache")
    assert auto_eprj3.is_file()
    assert all(ord(ch) < 128 and ch != " " for ch in auto_eprj3.as_posix())


def test_official_easyeda_format_validate_js_and_strict_lf_compliance(tmp_path: Path) -> None:
    ir = _sample_ir(topology="flange_mount")
    mcad_dir = tmp_path / "mcad_val"
    manifest = generate_enclosure(ir, mcad_dir)

    epcb2 = tmp_path / "PCB_Validate.epcb2"
    epcb2.write_text(
        '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB","client":"1f0f511a4641034c","uuid":"91ace96648894616"}|\r\n'
        '{"type":"POLY","ticket":2,"id":"16b7c4a1e9d2b6f8"}||{"layerId":11,"path":[["R",0,1417.32,1968.5,1417.32,0,118.11]]}\r\n',
        encoding="utf-8",
    )
    synthesize_native_shell_records_into_epcb2(epcb2, ir, manifest)

    raw_bytes = epcb2.read_bytes()
    assert b"\r\n" not in raw_bytes, ".epcb2 MUST strictly use LF (\\n), never CRLF"

    synth_records: list[str] = []
    for ln in raw_bytes.decode("utf-8").split("\n"):
        outer = json.loads(ln.rstrip("|").split("||")[0])
        inner = json.loads(ln.rstrip("|").split("||")[1])
        if outer.get("type") in ("SHELL", "BOSS", "CREASE", "SHELL_ENTITY"):
            assert isinstance(inner["groupId"], str) and inner["groupId"] == ""
            assert "zIndex" in inner
            synth_records.append(ln)

    assert len(synth_records) >= 14

    # Also verify all archived backfilled `.epcb2` files in `examples/` are strict LF & schema-valid
    archived_epcb2s = [
        REPO_ROOT / "examples/case01_555_breathing/iter1_eco_resolved/breathing-led-555/pcb/PCB1.epcb2",
        REPO_ROOT / "examples/case02_oled_control_panel/eprj3_with_3d_shell/oled-control-panel/pcb/PCB1.epcb2",
        REPO_ROOT / "examples/case03_trap_diagnosis_and_guard/subcase_a_traps/iter1_eco_resolved/trap-control-board/pcb/PCB1.epcb2",
    ]
    for arch_p in archived_epcb2s:
        arch_raw = arch_p.read_bytes()
        assert b"\r\n" not in arch_raw, f"CRLF found in archived {arch_p}"
        for ln in arch_raw.decode("utf-8").split("\n"):
            if "||" not in ln:
                continue
            h_part, b_part = ln.split("||", 1)
            outer = json.loads(h_part)
            if outer.get("type") in ("SHELL", "BOSS", "CREASE", "SHELL_ENTITY"):
                b_clean = b_part[:-1] if b_part.endswith("|") else b_part
                inner = json.loads(b_clean)
                assert inner["groupId"] == "" and "zIndex" in inner
                synth_records.append(ln)

    validate_js = Path("C:/Users/Administrator/.gemini/config/skills/easyeda-format-skill/validate.js")
    if validate_js.is_file():
        records_json_file = tmp_path / "synth_records_to_validate.json"
        records_json_file.write_text(json.dumps(synth_records), encoding="utf-8", newline="\n")
        js_check = (
            "const fs = require('fs');"
            f"const v = require({json.dumps(validate_js.as_posix())});"
            "const lines = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));"
            "const bad = [];"
            "for (const ln of lines) {"
            "  const i = ln.indexOf('||');"
            "  const outer = JSON.parse(ln.slice(0, i));"
            "  const bRaw = ln.slice(i + 2);"
            "  const inner = JSON.parse(bRaw.endsWith('|') ? bRaw.slice(0, -1) : bRaw);"
            "  const r1 = v.validateOuter(outer);"
            "  const r2 = v.validateFormat(outer.type, inner, 'PCB');"
            "  if (!r1.valid || !r2.valid) bad.push({type: outer.type, e1: r1.errors, e2: r2.errors});"
            "}"
            "if (bad.length) { console.error(JSON.stringify(bad)); process.exit(1); }"
        )
        proc = subprocess.run(
            ["node", "-e", js_check, records_json_file.as_posix()],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"Official validate.js failed: {proc.stderr}"


@pytest.mark.parametrize("subtype", sorted(CONNECTOR_CUTOUT_PROFILES.keys()))
def test_all_eight_edge_connector_cutout_profiles_and_plug_sweeps(subtype: str) -> None:
    ir = _sample_ir(topology="standard")
    prof = CONNECTOR_CUTOUT_PROFILES[subtype]
    port = ir.components[0]
    port.designator = "J_PORT"
    port.category = "usb_c" if subtype == "usb_c" else "connector"
    port.connector_subtype = subtype
    port.height_mm = max(2.2, prof["open_h"] - 0.4)
    port.bbox_max_mm[2] = 1.6 + port.height_mm

    built = build_enclosure_solids(ir)
    assert built["bottom_shell"].is_valid
    assert built["top_shell"].is_valid
    assert "J_PORT" in built["plug_sweeps"]
    sweep = built["plug_sweeps"]["J_PORT"]
    assert _safe_intersect_volume(built["top_shell"], sweep) == 0.0
    assert _safe_intersect_volume(built["bottom_shell"], sweep) == 0.0


def test_lcsc_part_code_and_connector_subtype_detection() -> None:
    assert _extract_lcsc_part_code({"Supplier Part": "C2765186"}) == "C2765186"
    assert _extract_lcsc_part_code({"BOM_Supplier Part": "立创商城 C965812 现货"}) == "C965812"
    assert _detect_connector_subtype("J1", "RJ45_HR911105A", "Ethernet", "connector") == "rj45"
    assert _detect_connector_subtype("DC1", "DC-005-2.0", "12V_IN", "connector") == "dc_jack"
    assert _detect_connector_subtype("TF1", "TF-01A_MICROSD", "SD_SLOT", "connector") == "sd_card"
    assert _detect_connector_subtype("CN1", "CONN-TH_KF301-2P", "OUT", "connector") == "terminal_block"
    assert _detect_connector_subtype("PJ1", "AUDIO-PJ-320A", "LINE_OUT", "connector") == "audio_jack"


def test_true_circular_board_cylindrical_shell_watertight_and_zero_collision(tmp_path: Path) -> None:
    ir = _sample_ir(topology="standard", fastening="screw_boss")
    ir.board = BoardOutlineSpec(
        min_x_mm=0.0,
        min_y_mm=0.0,
        max_x_mm=50.0,
        max_y_mm=50.0,
        width_mm=50.0,
        height_mm=50.0,
        thickness_mm=1.6,
        corner_radius_mm=25.0,
        layers=2,
        shape_kind="circle",
    )
    ir.mounting_holes = [
        MountingHoleSpec("MH1", 10.0, 25.0, 10.0, 25.0, 2.7, 4.4, "M2.5", 10.0),
        MountingHoleSpec("MH2", 40.0, 25.0, 40.0, 25.0, 2.7, 4.4, "M2.5", 10.0),
    ]
    # Keep components inside R=25mm circle centered at (25, 25)
    ir.components = [
        c for c in ir.components if c.designator in ("U1", "SW1")
    ]
    for c in ir.components:
        c.x_mm = c.step_x_mm = 25.0
        c.y_mm = c.step_y_mm = 16.0 if c.designator == "U1" else 34.0
        c.bbox_min_mm = [c.step_x_mm - 2.5, c.step_y_mm - 2.5, 1.6]
        c.bbox_max_mm = [c.step_x_mm + 2.5, c.step_y_mm + 2.5, 1.6 + c.height_mm]

    manifest = generate_enclosure(ir, tmp_path / "circle_mcad")
    assert manifest["bottom_valid"] is True
    assert manifest["top_valid"] is True
    built = build_enclosure_solids(ir)
    assert _safe_intersect_volume(built["top_shell"], built["bottom_shell"]) == 0.0

    epcb2 = tmp_path / "Circle.epcb2"
    epcb2.write_text(
        '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB","client":"1f0f511a4641034c","uuid":"91ace96648894616"}\n',
        encoding="utf-8",
        newline="\n",
    )
    synthesize_native_shell_records_into_epcb2(epcb2, ir, manifest)
    shell_line = next(
        ln for ln in epcb2.read_text(encoding="utf-8").splitlines() if '"type":"SHELL"' in ln
    )
    shell_body = json.loads(shell_line.rstrip("|").split("||")[1])
    assert shell_body["path"][0][0] == "CIRCLE"


def test_2d_8_direction_eco_escape_solver_avoids_blocked_primary_axis() -> None:
    ir = _sample_ir()
    # Place C_CORNER overlapping MH3 (45.5, 31.5)
    c_corner = ComponentSpec(
        designator="C_CORNER",
        primitive_id="id_cc",
        package="C0805",
        value="10uF",
        category="capacitor",
        layer="top",
        x_mm=43.2,
        y_mm=31.5,
        step_x_mm=43.2,
        step_y_mm=31.5,
        rotation_deg=0.0,
        body_width_mm=2.0,
        body_length_mm=1.4,
        height_mm=1.25,
        bbox_min_mm=[42.2, 30.8, 1.6],
        bbox_max_mm=[44.2, 32.2, 2.85],
    )
    ir.components.append(c_corner)
    # Unobstructed: primary interior orthogonal axis (-X) succeeds directly with dy == 0
    _, dx_free, dy_free = _propose_escape_vector(c_corner, ir)
    assert dx_free < -0.5
    assert dy_free == pytest.approx(0.0)

    # Now block the -X corridor at (40.5, 31.5) with an adjacent IC so 1D X-push would collide!
    u_block = ComponentSpec(
        designator="U_BLOCK",
        primitive_id="id_ub",
        package="SOIC-8",
        value="NE555",
        category="ic",
        layer="top",
        x_mm=40.2,
        y_mm=31.5,
        step_x_mm=40.2,
        step_y_mm=31.5,
        rotation_deg=0.0,
        body_width_mm=3.6,
        body_length_mm=4.8,
        height_mm=1.75,
        bbox_min_mm=[38.4, 29.1, 1.6],
        bbox_max_mm=[42.0, 33.9, 3.35],
        locked=True,
    )
    ir.components.append(u_block)
    cause, dx_esc, dy_esc = _propose_escape_vector(c_corner, ir)
    assert "MH3" in cause
    # 2D 8-direction optimizer escapes along -Y / diagonal into clear board interior!
    assert dy_esc < -1.0


def test_jlc_ecosystem_6in1_audit_and_acrylic_front_panel_dxf_svg(tmp_path: Path) -> None:
    ir = _sample_ir()
    ir.components[0].lcsc_part = "C2765186"
    ir.components[1].lcsc_part = "C16580"
    ir.components.append(
        ComponentSpec(
            designator="OLED1",
            primitive_id="id_oled",
            package="OLED_096",
            value="SSD1306",
            category="oled_display",
            layer="top",
            x_mm=25.0,
            y_mm=18.0,
            step_x_mm=25.0,
            step_y_mm=18.0,
            rotation_deg=0.0,
            body_width_mm=27.0,
            body_length_mm=27.0,
            height_mm=3.8,
            bbox_min_mm=[11.5, 4.5, 1.6],
            bbox_max_mm=[38.5, 31.5, 5.4],
            lcsc_part="C5248090",
        )
    )
    mcad_m = generate_enclosure(ir, tmp_path / "mcad_eco")
    panel = export_jlc_acrylic_front_panel(ir, tmp_path / "panel_out")
    assert panel["ok"] is True
    assert panel["mounting_hole_count"] == 4
    assert panel["transparent_window_count"] >= 1
    assert panel["laser_cutout_count"] >= 1

    dxf_bytes = Path(panel["dxf_path"]).read_bytes()
    assert b"\r\n" not in dxf_bytes
    dxf_txt = dxf_bytes.decode("utf-8")
    assert "$INSUNITS\n70\n4" in dxf_txt
    assert "WINDOWS" in dxf_txt and "CUTOUTS" in dxf_txt and "OUTLINE" in dxf_txt
    assert Path(panel["svg_path"]).is_file()

    audit = evaluate_jlc_ecosystem_readiness(ir, mcad_m, front_panel=panel)
    assert audit["jlcpcb_free_coupon"]["eligible"] is True
    assert audit["jlcpcb_free_coupon"]["estimated_bare_pcb_cny"] == 0.0
    assert audit["jlcsmt_lcsc_bom"]["with_lcsc_code_count"] == 3
    assert audit["estimated_one_stop_prototype_cny"]["full_kit_with_acrylic_panel_cny"] > 15.0

    # Verify oversized board (>100mm) is flagged as ineligible for free prototype coupon
    ir.board.width_mm = 125.0
    audit_big = evaluate_jlc_ecosystem_readiness(ir, mcad_m, front_panel=panel)
    assert audit_big["jlcpcb_free_coupon"]["eligible"] is False
