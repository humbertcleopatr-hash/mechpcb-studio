"""Command-line entrypoint for MechPCB Studio (`mechpcb` v0.2)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from mechpcb import __version__


def _add_enclosure_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--max-height", type=float, default=None, help="Optional max external enclosure height (mm)")
    p.add_argument("--boss-od", type=float, default=6.0, help="Mounting boss outer diameter (mm)")
    p.add_argument(
        "--topology",
        choices=["standard", "desktop_tilt", "flange_mount"],
        default="standard",
        help="Enclosure shell family topology",
    )
    p.add_argument("--tilt-deg", type=float, default=0.0, help="Desktop tilt angle in degrees (for desktop_tilt)")
    p.add_argument(
        "--fastening",
        choices=["screw_boss", "snap_fit", "hybrid"],
        default="screw_boss",
        help="Shell fastening mechanism",
    )
    p.add_argument("--no-cantilever-buttons", action="store_true", help="Use simple button holes instead of cantilever beams")
    p.add_argument("--no-thermal-vents", action="store_true", help="Disable automatic thermal convection louvers")
    p.add_argument("--forbid-cutout", action="store_true", help="Forbid top skylight cutouts under tight height constraints")
    p.add_argument("--forbid-part-swap", action="store_true", help="Forbid low-profile component replacement")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mechpcb",
        description="MechPCB Studio: Closed-loop ECAD-MCAD 3D zero-interference co-design CLI",
    )
    parser.add_argument("--version", action="version", version=f"mechpcb-studio {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Probe official lceda-pro CLI bridge and OpenCASCADE runtime")
    p_doc.add_argument("--cli", default=None, help="Explicit path to lceda-pro executable")

    p_imp = sub.add_parser(
        "import-epro2",
        help="Losslessly convert single-file .epro2 (or Chinese/spaced .eprj3) into pure-ASCII strict-LF .eprj3",
    )
    p_imp.add_argument("--epro2", required=True, help="Path to .epro2 archive or non-ASCII .eprj3 project")
    p_imp.add_argument("--out-dir", default=None, help="Optional target ASCII directory for unpacked .eprj3")

    p_ext = sub.add_parser("extract", help="Extract mecad_ir.json + export PCB.step + calibrate 2D<->3D coords")
    p_ext.add_argument("--project", required=True, help="Path to .eprj3 folder/file or .epro2 archive (supports Chinese/spaced paths)")
    p_ext.add_argument("--out", required=True, help="Output path for mecad_ir.json")
    p_ext.add_argument("--step-out", default=None, help="Optional explicit output path for PCB.step")
    _add_enclosure_flags(p_ext)
    p_ext.add_argument("--cli", default=None, help="Explicit path to lceda-pro executable")

    p_gen = sub.add_parser("generate-shell", help="Generate parametric Top & Bottom 3D enclosure (.STEP + .STL)")
    p_gen.add_argument("--ir", required=True, help="Input mecad_ir.json path")
    p_gen.add_argument("--out-dir", required=True, help="Output directory for CAD artifacts")

    p_chk = sub.add_parser("check-collision", help="Run OpenCASCADE 3D boolean interference, plug-sweep & trap check")
    p_chk.add_argument("--ir", required=True, help="Input mecad_ir.json path")
    p_chk.add_argument("--mcad-dir", required=True, help="Directory containing generated STEP shells")
    p_chk.add_argument("--out", required=True, help="Output path for collision_report.json")

    p_eco = sub.add_parser("solve-eco", help="Execute surgical PCB component push & local reroute ECO via lceda-pro")
    p_eco.add_argument("--project", required=True, help="Target .eprj3 folder or file")
    p_eco.add_argument("--ir", required=True, help="Input mecad_ir.json path")
    p_eco.add_argument("--collision", required=True, help="Input collision_report.json path")
    p_eco.add_argument("--out-dir", required=True, help="Output directory for post-ECO verification artifacts")
    p_eco.add_argument("--cli", default=None, help="Explicit path to lceda-pro executable")

    p_pack = sub.add_parser("pack-manufacture", help="Export JLCPCB Gerber/BOM/CPL, custom acrylic panel DXF/SVG, and .epcb2 3D shell")
    p_pack.add_argument("--project", required=True, help="Target .eprj3 folder/file or .epro2 archive")
    p_pack.add_argument("--out-dir", required=True, help="Output directory for Gerber/BOM/CPL")
    p_pack.add_argument("--ir", default=None, help="Optional mecad_ir.json for 3D shell backfill / panel DXF")
    p_pack.add_argument("--mcad-manifest", default=None, help="Optional mcad_manifest.json for 3D shell backfill")
    p_pack.add_argument("--export-panel", action="store_true", help="Also export 1:1 mm front_panel_acrylic.dxf + SVG")
    p_pack.add_argument("--cli", default=None, help="Explicit path to lceda-pro executable")

    p_pan = sub.add_parser(
        "export-panel",
        help="Export 1:1 mm custom acrylic front panel (.DXF + .SVG) & JLCPCB 6-in-1 ecosystem cost audit",
    )
    p_pan.add_argument("--ir", required=True, help="Input mecad_ir.json path")
    p_pan.add_argument("--out-dir", required=True, help="Output directory for front_panel_acrylic.dxf & SVG")
    p_pan.add_argument("--mcad-manifest", default=None, help="Optional mcad_manifest.json for Sanweihou 3D print quote")

    p_pipe = sub.add_parser("pipeline", help="Run full Extract -> Feasibility Guard -> MCAD -> Collision/Trap -> ECO -> Pack loop")
    p_pipe.add_argument("--project", required=True, help="Target .eprj3 folder/file or .epro2 archive (supports Chinese/spaced paths)")
    p_pipe.add_argument("--out-dir", required=True, help="Output directory for all artifacts and reports")
    _add_enclosure_flags(p_pipe)
    p_pipe.add_argument("--pack-manufacture", action="store_true", help="Export Gerber + BOM + CPL via lceda-pro CLI")
    p_pipe.add_argument("--backfill-shell", action="store_true", help="Backfill TPcbShell 3D preview into .eprj3 copy")
    p_pipe.add_argument("--cli", default=None, help="Explicit path to lceda-pro executable")

    p_eval = sub.add_parser(
        "eval-vendor",
        help="Run all 4 official acceptance scenarios for a model vendor and archive standardized multi-model proof",
    )
    p_eval.add_argument("--vendor", required=True, help="Model vendor name (e.g. Google, Anthropic, OpenAI, xAI, DeepSeek)")
    p_eval.add_argument("--model", required=True, help="Exact model name and version (e.g. 'Claude Opus 5.5', 'GLM 5.4')")
    p_eval.add_argument("--host", required=True, help="Agent host environment (e.g. 'Cursor Ultra', '豆包工作')")
    p_eval.add_argument("--eval-root", default=None, help="Override multi_model_eval root directory")
    p_eval.add_argument("--keep-binaries", action="store_true", help="Retain intermediate _work CAD/Gerber binaries")
    p_eval.add_argument("--cli", default=None, help="Explicit path to lceda-pro executable")

    p_mcp = sub.add_parser(
        "mcp",
        help="Run standard Model Context Protocol (MCP) JSON-RPC 2.0 stdio server for AI Agent hosts",
    )
    p_mcp.add_argument(
        "--print-config",
        action="store_true",
        help="Print ready-to-paste mcpServers JSON configuration snippet and exit",
    )

    p_dash = sub.add_parser(
        "build-dashboard",
        help="Tessellate verified OpenCASCADE B-rep cases into offline WebGL 3D mesh bundle for MECHPCB_DASHBOARD.html",
    )
    p_dash.add_argument(
        "--out",
        default=None,
        help="Output JS bundle path (defaults to docs/mechpcb_3d_meshes.js)",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "doctor":
        import build123d
        from mechpcb.lceda_driver import LCEDADriver

        drv = LCEDADriver(args.cli)
        doc = drv.doctor()
        print(
            json.dumps(
                {
                    "ok": True,
                    "mechpcb_version": __version__,
                    "lceda_executable": drv.executable,
                    "lceda_version": drv.version,
                    "lceda_bridge": doc,
                    "build123d_version": build123d.__version__,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    if args.command == "import-epro2":
        from mechpcb.epro2_importer import resolve_project_to_ascii_eprj3, unpack_epro2_to_eprj3

        src = Path(args.epro2).resolve()
        if src.is_file() and src.suffix.lower() == ".epro2" and args.out_dir:
            eprj3_p = unpack_epro2_to_eprj3(src, out_dir=args.out_dir)
        else:
            eprj3_p = resolve_project_to_ascii_eprj3(src, cache_root=args.out_dir)
        print(
            json.dumps(
                {
                    "ok": True,
                    "source_path": src.as_posix(),
                    "eprj3_path": eprj3_p.as_posix(),
                    "project_dir": eprj3_p.parent.as_posix(),
                    "line_ending": "LF",
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    if args.command == "extract":
        from mechpcb.ecad_bridge import extract_mecad_ir

        ir = extract_mecad_ir(
            project_path=args.project,
            out_ir_path=args.out,
            step_out_path=args.step_out,
            max_external_height_mm=args.max_height,
            boss_od_mm=args.boss_od,
            topology=args.topology,
            tilt_deg=args.tilt_deg,
            fastening=args.fastening,
            cantilever_buttons=not args.no_cantilever_buttons,
            thermal_vents=not args.no_thermal_vents,
            forbid_cutout=args.forbid_cutout,
            forbid_part_swap=args.forbid_part_swap,
            cli_executable=args.cli,
        )
        print(json.dumps({"ok": True, "ir_path": str(Path(args.out).resolve()), "step_path": ir.step_path}, indent=2))
        return 0

    if args.command == "generate-shell":
        from mechpcb.mcad_generator import generate_enclosure
        from mechpcb.schema import MecadIR

        ir = MecadIR.load(args.ir)
        manifest = generate_enclosure(ir, args.out_dir)
        print(json.dumps({"ok": True, **manifest}, indent=2, ensure_ascii=False))
        return 0

    if args.command == "check-collision":
        from mechpcb.interference_solver import evaluate_interferences
        from mechpcb.schema import MecadIR

        ir = MecadIR.load(args.ir)
        report = evaluate_interferences(ir, args.mcad_dir, args.out)
        print(json.dumps({"ok": True, **report}, indent=2, ensure_ascii=False))
        return 0

    if args.command == "solve-eco":
        from mechpcb.interference_solver import run_eco_remediation_loop

        result = run_eco_remediation_loop(
            project_path=args.project,
            ir_path=args.ir,
            collision_report_path=args.collision,
            out_dir=args.out_dir,
            cli_executable=args.cli,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result.get("ok") else 1

    if args.command == "pack-manufacture":
        from mechpcb.deliverable_packager import (
            backfill_3d_shell_to_eprj3,
            export_jlc_acrylic_front_panel,
            export_jlc_production_package,
        )
        from mechpcb.schema import MecadIR

        prod = export_jlc_production_package(args.project, args.out_dir, cli_executable=args.cli)
        backfill = None
        panel = None
        if args.ir:
            ir = MecadIR.load(args.ir)
            if args.mcad_manifest:
                mcad_m = json.loads(Path(args.mcad_manifest).read_text(encoding="utf-8"))
                backfill = backfill_3d_shell_to_eprj3(args.project, ir, mcad_m, cli_executable=args.cli)
            if args.export_panel:
                panel = export_jlc_acrylic_front_panel(ir, Path(args.out_dir) / "panel_jlc")
        out = {"ok": prod["ok"], "production_package": prod, "shell_backfill": backfill, "front_panel": panel}
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0 if prod["ok"] else 1

    if args.command == "export-panel":
        from mechpcb.deliverable_packager import evaluate_jlc_ecosystem_readiness, export_jlc_acrylic_front_panel
        from mechpcb.schema import MecadIR

        ir = MecadIR.load(args.ir)
        panel = export_jlc_acrylic_front_panel(ir, args.out_dir)
        mcad_m = (
            json.loads(Path(args.mcad_manifest).read_text(encoding="utf-8"))
            if args.mcad_manifest and Path(args.mcad_manifest).is_file()
            else {"bottom_volume_mm3": 0.0, "top_volume_mm3": 0.0}
        )
        audit = evaluate_jlc_ecosystem_readiness(ir, mcad_m, front_panel=panel)
        print(json.dumps({"ok": True, "front_panel": panel, "jlc_ecosystem_audit": audit}, indent=2, ensure_ascii=False))
        return 0

    if args.command == "pipeline":
        from mechpcb.interference_solver import run_full_pipeline

        result = run_full_pipeline(
            project_path=args.project,
            out_dir=args.out_dir,
            max_external_height_mm=args.max_height,
            boss_od_mm=args.boss_od,
            topology=args.topology,
            tilt_deg=args.tilt_deg,
            fastening=args.fastening,
            cantilever_buttons=not args.no_cantilever_buttons,
            thermal_vents=not args.no_thermal_vents,
            forbid_cutout=args.forbid_cutout,
            forbid_part_swap=args.forbid_part_swap,
            pack_manufacture=args.pack_manufacture,
            backfill_shell=args.backfill_shell,
            cli_executable=args.cli,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if (result.get("ok") or result.get("interception_pass")) else 1

    if args.command == "eval-vendor":
        from mechpcb.eval_harness import run_vendor_eval_suite

        result = run_vendor_eval_suite(
            vendor=args.vendor,
            model=args.model,
            host=args.host,
            eval_root=args.eval_root,
            cli_executable=args.cli,
            keep_binaries=args.keep_binaries,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result.get("ok") else 1

    if args.command == "mcp":
        from mechpcb.mcp_server import build_mcp_client_config, serve_stdio

        if args.print_config:
            print(json.dumps(build_mcp_client_config(), indent=2, ensure_ascii=False))
            return 0
        return serve_stdio()

    if args.command == "build-dashboard":
        from mechpcb.webgl_exporter import build_dashboard_mesh_bundle

        info = build_dashboard_mesh_bundle(out_js_path=args.out)
        print(json.dumps({"ok": True, **info}, indent=2, ensure_ascii=False))
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
