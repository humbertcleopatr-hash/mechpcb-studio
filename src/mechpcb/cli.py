"""Command-line entrypoint for MechPCB Studio (`mechpcb`)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from mechpcb import __version__


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mechpcb",
        description="MechPCB Studio: Closed-loop ECAD-MCAD 3D zero-interference co-design CLI",
    )
    parser.add_argument("--version", action="version", version=f"mechpcb-studio {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Probe official lceda-pro CLI bridge and OpenCASCADE runtime")
    p_doc.add_argument("--cli", default=None, help="Explicit path to lceda-pro executable")

    p_ext = sub.add_parser("extract", help="Extract mecad_ir.json + export PCB.step + calibrate 2D<->3D coords")
    p_ext.add_argument("--project", required=True, help="Path to .eprj3 folder or file")
    p_ext.add_argument("--out", required=True, help="Output path for mecad_ir.json")
    p_ext.add_argument("--step-out", default=None, help="Optional explicit output path for PCB.step")
    p_ext.add_argument("--max-height", type=float, default=None, help="Optional max external enclosure height (mm)")
    p_ext.add_argument("--boss-od", type=float, default=6.0, help="Mounting boss outer diameter (mm)")
    p_ext.add_argument("--cli", default=None, help="Explicit path to lceda-pro executable")

    p_gen = sub.add_parser("generate-shell", help="Generate parametric Top & Bottom 3D enclosure (.STEP + .STL)")
    p_gen.add_argument("--ir", required=True, help="Input mecad_ir.json path")
    p_gen.add_argument("--out-dir", required=True, help="Output directory for CAD artifacts")

    p_chk = sub.add_parser("check-collision", help="Run OpenCASCADE 3D boolean interference & plug-sweep check")
    p_chk.add_argument("--ir", required=True, help="Input mecad_ir.json path")
    p_chk.add_argument("--mcad-dir", required=True, help="Directory containing generated STEP shells")
    p_chk.add_argument("--out", required=True, help="Output path for collision_report.json")

    p_eco = sub.add_parser("solve-eco", help="Execute surgical PCB component push & local reroute ECO via lceda-pro")
    p_eco.add_argument("--project", required=True, help="Target .eprj3 folder or file")
    p_eco.add_argument("--ir", required=True, help="Input mecad_ir.json path")
    p_eco.add_argument("--collision", required=True, help="Input collision_report.json path")
    p_eco.add_argument("--out-dir", required=True, help="Output directory for post-ECO verification artifacts")
    p_eco.add_argument("--cli", default=None, help="Explicit path to lceda-pro executable")

    p_pipe = sub.add_parser("pipeline", help="Run full Extract -> Generate -> Collision Check -> Auto-ECO loop")
    p_pipe.add_argument("--project", required=True, help="Target .eprj3 folder or file")
    p_pipe.add_argument("--out-dir", required=True, help="Output directory for all artifacts and reports")
    p_pipe.add_argument("--max-height", type=float, default=None, help="Optional max external enclosure height (mm)")
    p_pipe.add_argument("--boss-od", type=float, default=6.0, help="Mounting boss outer diameter (mm)")
    p_pipe.add_argument("--cli", default=None, help="Explicit path to lceda-pro executable")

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

    if args.command == "extract":
        from mechpcb.ecad_bridge import extract_mecad_ir

        ir = extract_mecad_ir(
            project_path=args.project,
            out_ir_path=args.out,
            step_out_path=args.step_out,
            max_external_height_mm=args.max_height,
            boss_od_mm=args.boss_od,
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

    if args.command == "pipeline":
        from mechpcb.interference_solver import run_full_pipeline

        result = run_full_pipeline(
            project_path=args.project,
            out_dir=args.out_dir,
            max_external_height_mm=args.max_height,
            boss_od_mm=args.boss_od,
            cli_executable=args.cli,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result.get("ok") else 1

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
