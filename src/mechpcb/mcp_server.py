"""Standard Model Context Protocol (MCP) JSON-RPC 2.0 `stdio` Server for MechPCB Studio (`v0.3.0`).

Exposes fine-grained, deterministic ECAD-MCAD co-design tools (`mechpcb_*`) over standard MCP
`stdio` transport so any LLM Agent host (Claude Code, Cursor, Google Antigravity, OpenAI Codex,
Trae, Doubao Work, or JLCEDA Official Agent) can perceive 3D geometry diagnostics, reason over
engineering trade-offs (skylight vs. LCSC low-profile part swap vs. surgical PCB push), and
orchestrate closed-loop zero-interference hardware delivery.
"""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
import sys
import traceback
from typing import Any, BinaryIO

from mechpcb import __version__

SUPPORTED_PROTOCOL_VERSIONS = ("2025-03-26", "2024-11-05")


MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "mechpcb_doctor",
        "description": (
            "Probe official JLCEDA Pro (`lceda-pro` v4.1.70+) native CLI bridge status "
            "and OpenCASCADE (`build123d`) 3D B-rep geometry kernel version."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "cli_executable": {
                    "type": "string",
                    "description": "Optional explicit path to lceda-pro executable.",
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "mechpcb_import_epro2",
        "description": (
            "Losslessly convert a single-file JLCEDA Pro / OSHWHub `.epro2` archive (including Chinese or "
            "space-containing filenames) or stage a non-ASCII `.eprj3` project into a pure-ASCII, strict-`LF` "
            "`.eprj3` directory workspace ready for headless `lceda-pro` CLI and Git collaboration."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_path": {
                    "type": "string",
                    "description": "Path to `.epro2` file or `.eprj3` project (Chinese/spaces supported).",
                },
                "out_dir": {
                    "type": "string",
                    "description": "Optional target pure-ASCII directory for the converted `.eprj3` workspace.",
                },
            },
            "required": ["source_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mechpcb_extract_ir",
        "description": (
            "Extract unified ECAD-MCAD Intermediate Representation (`mecad_ir.json`) from a local "
            "JLCEDA Pro `.eprj3` project or `.epro2` archive (including Chinese/spaced paths), "
            "export true 3D `PCB.step`, and calibrate 2D(mil)<->3D(mm) datum coordinates (`RMS < 0.05 mm`)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": "Path to `.eprj3` directory/file or `.epro2` archive."},
                "out_ir_path": {"type": "string", "description": "Destination path for `mecad_ir.json`."},
                "step_out_path": {"type": "string", "description": "Optional explicit path for exported `PCB.step`."},
                "topology": {
                    "type": "string",
                    "enum": ["standard", "desktop_tilt", "flange_mount"],
                    "default": "standard",
                    "description": "Target enclosure shell family topology.",
                },
                "tilt_deg": {"type": "number", "default": 0.0, "description": "Desktop ergonomic tilt angle in degrees (for desktop_tilt)."},
                "fastening": {
                    "type": "string",
                    "enum": ["screw_boss", "snap_fit", "hybrid"],
                    "default": "screw_boss",
                    "description": "Shell fastening mechanism.",
                },
                "boss_od_mm": {"type": "number", "default": 6.0, "description": "Mounting boss outer diameter (mm)."},
                "max_external_height_mm": {"type": "number", "description": "Optional maximum external enclosure height constraint (mm)."},
                "cantilever_buttons": {"type": "boolean", "default": True, "description": "Enable 3D-printed U-slot cantilever buttons."},
                "thermal_vents": {"type": "boolean", "default": True, "description": "Enable top convection louvers above >=500mW ICs."},
                "forbid_cutout": {"type": "boolean", "default": False, "description": "Forbid top skylight cutouts under tight height constraints."},
                "forbid_part_swap": {"type": "boolean", "default": False, "description": "Forbid LCSC low-profile component replacement."},
            },
            "required": ["project_path", "out_ir_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mechpcb_diagnose_feasibility_and_traps",
        "description": (
            "Run Gate-0 Z-axis stackup mathematical feasibility/impossibility proof (returning 3 quantified "
            "trade-off plans when constrained) and scan `mecad_ir.json` for 3 classic mechatronic assembly "
            "traps (`TRAP_RECESSED_CONNECTOR`, `TRAP_EDGE_STARVED_HOLE`, `TRAP_SEALED_THERMAL_HOTSPOT`). "
            "Supports dynamic constraint overrides so the Agent can compare engineering trade-offs before generating CAD."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ir_path": {"type": "string", "description": "Path to `mecad_ir.json`."},
                "max_external_height_mm": {"type": "number", "description": "Optional override for max external height (mm)."},
                "forbid_cutout": {"type": "boolean", "description": "Optional override for forbid_cutout."},
                "forbid_part_swap": {"type": "boolean", "description": "Optional override for forbid_part_swap."},
                "thermal_vents": {"type": "boolean", "description": "Optional override for thermal_vents."},
                "fastening": {
                    "type": "string",
                    "enum": ["screw_boss", "snap_fit", "hybrid"],
                    "description": "Optional override for fastening mode.",
                },
            },
            "required": ["ir_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mechpcb_generate_enclosure",
        "description": (
            "Generate watertight OpenCASCADE B-rep Top & Bottom 3D enclosure solids (`.STEP` assembly "
            "+ support-free print-bed `.STL` + JLCPCB Sanweihou 9600 resin / PA12 nylon mass & cost estimate) "
            "from `mecad_ir.json`."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ir_path": {"type": "string", "description": "Input `mecad_ir.json` path."},
                "out_dir": {"type": "string", "description": "Output directory for generated `.STEP`/`.STL` CAD artifacts."},
            },
            "required": ["ir_path", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mechpcb_check_3d_collision",
        "description": (
            "Execute exact OpenCASCADE 3D B-rep boolean volume intersections (`top & bottom`, "
            "`shells & substrate`, `shells & components`, `external_cable_overmould_plug_sweeps`) and "
            "return per-designator collision volumes (`mm³`) plus remediation proposals (PCB push vector, "
            "conformal skylight, LCSC low-profile part swap, or MCAD boss D-cut)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ir_path": {"type": "string", "description": "Input `mecad_ir.json` path."},
                "mcad_dir": {"type": "string", "description": "Directory containing generated STEP enclosure solids."},
                "out_report_path": {"type": "string", "description": "Optional path to save `collision_report.json`."},
            },
            "required": ["ir_path", "mcad_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mechpcb_apply_surgical_eco",
        "description": (
            "Drive JLCEDA Pro (`lceda-pro`) native CLI to remediate 3D collisions and assembly traps via "
            "surgical PCB component push or LCSC low-profile part swap + obstacle-aware dogleg trace rerouting "
            "+ copper pour rebuild + native `sch_Drc` (ERC) & `pcb_Drc` (DRC) zero-violation verification "
            "(protected by transactional `.epcb2` rollback and MCAD boss D-cut fallback), then re-verify `0.0000 mm³`."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": "Target `.eprj3` directory or file."},
                "ir_path": {"type": "string", "description": "Initial `mecad_ir.json` path."},
                "collision_report_path": {"type": "string", "description": "Initial `collision_report.json` path."},
                "out_dir": {"type": "string", "description": "Output directory for post-ECO `.eprj3`, CAD, and verification reports."},
            },
            "required": ["project_path", "ir_path", "collision_report_path", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mechpcb_pack_and_backfill",
        "description": (
            "Export JLCPCB/SMT production package (`Gerber_JLCPCB.zip`, UTF-8 `BOM`, `CPL`) via `lceda-pro` CLI "
            "and optionally synthesize full native `.epcb2` 3D enclosure primitives (`TPcbShell` + `TPcbBoss` "
            "+ `TPcbCrease` + `TPcbShellEntity` side USB-C opening, OLED window, buttons, louvers, flange ears)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": "Target `.eprj3` directory or file."},
                "out_dir": {"type": "string", "description": "Output directory for `Gerber_JLCPCB.zip`, `BOM`, and `CPL`."},
                "ir_path": {"type": "string", "description": "Optional `mecad_ir.json` path to trigger `.epcb2` native 3D shell backfill."},
                "mcad_manifest_path": {"type": "string", "description": "Optional `mcad_manifest.json` path for 3D shell backfill."},
            },
            "required": ["project_path", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mechpcb_export_front_panel",
        "description": (
            "Export 1:1 millimeter AutoCAD `AC1009` `front_panel_acrylic.dxf` + `front_panel_preview.svg` "
            "for JLCPCB Custom Panel Printing (嘉立创面板定制) and evaluate full-group 6-in-1 JLCPCB "
            "ecosystem manufacturing readiness (≤100×100mm Free PCB Coupon, LCSC C-code coverage, Sanweihou 3D print quote)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ir_path": {"type": "string", "description": "Input `mecad_ir.json` path."},
                "out_dir": {"type": "string", "description": "Output directory for `front_panel_acrylic.dxf` and `.svg`."},
                "mcad_manifest_path": {"type": "string", "description": "Optional `mcad_manifest.json` path for Sanweihou 3D print quote."},
            },
            "required": ["ir_path", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mechpcb_run_closed_loop_pipeline",
        "description": (
            "Run the complete end-to-end closed-loop workflow (`Extract -> Gate-0 Mathematical Z-Height Guard -> "
            "Parametric OpenCASCADE Shell -> 3D Boolean & Trap Check -> Surgical ECO -> JLCPCB Production Pack "
            "& Native .epcb2 3D Shell Backfill -> Chinese Engineering Report`)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": "Target `.eprj3` directory or file."},
                "out_dir": {"type": "string", "description": "Output directory for all artifacts and `MECHPCB_REPORT.md`."},
                "topology": {"type": "string", "enum": ["standard", "desktop_tilt", "flange_mount"], "default": "standard"},
                "tilt_deg": {"type": "number", "default": 0.0},
                "fastening": {"type": "string", "enum": ["screw_boss", "snap_fit", "hybrid"], "default": "screw_boss"},
                "boss_od_mm": {"type": "number", "default": 6.0},
                "max_external_height_mm": {"type": "number"},
                "cantilever_buttons": {"type": "boolean", "default": True},
                "thermal_vents": {"type": "boolean", "default": True},
                "forbid_cutout": {"type": "boolean", "default": False},
                "forbid_part_swap": {"type": "boolean", "default": False},
                "pack_manufacture": {"type": "boolean", "default": False},
                "backfill_shell": {"type": "boolean", "default": False},
            },
            "required": ["project_path", "out_dir"],
            "additionalProperties": False,
        },
    },
]


def _call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Dispatch a single MCP tool invocation deterministically."""
    if name == "mechpcb_doctor":
        import build123d
        from mechpcb.lceda_driver import LCEDADriver

        drv = LCEDADriver(arguments.get("cli_executable"))
        return {
            "ok": True,
            "mechpcb_version": __version__,
            "lceda_executable": drv.executable,
            "lceda_version": drv.version,
            "lceda_bridge": drv.doctor(),
            "build123d_version": build123d.__version__,
        }

    if name == "mechpcb_import_epro2":
        from mechpcb.epro2_importer import resolve_project_to_ascii_eprj3, unpack_epro2_to_eprj3

        src = Path(arguments["source_path"]).resolve()
        out_dir_arg = arguments.get("out_dir")
        if src.is_file() and src.suffix.lower() == ".epro2" and out_dir_arg:
            eprj3_p = unpack_epro2_to_eprj3(src, out_dir=out_dir_arg)
        else:
            eprj3_p = resolve_project_to_ascii_eprj3(src, cache_root=out_dir_arg)
        return {
            "ok": True,
            "source_path": src.as_posix(),
            "eprj3_path": eprj3_p.as_posix(),
            "project_dir": eprj3_p.parent.as_posix(),
            "line_ending": "LF",
        }

    if name == "mechpcb_extract_ir":
        from mechpcb.ecad_bridge import extract_mecad_ir

        ir = extract_mecad_ir(
            project_path=arguments["project_path"],
            out_ir_path=arguments["out_ir_path"],
            step_out_path=arguments.get("step_out_path"),
            max_external_height_mm=arguments.get("max_external_height_mm"),
            boss_od_mm=float(arguments.get("boss_od_mm", 6.0)),
            topology=str(arguments.get("topology", "standard")),
            tilt_deg=float(arguments.get("tilt_deg", 0.0)),
            fastening=str(arguments.get("fastening", "screw_boss")),
            cantilever_buttons=bool(arguments.get("cantilever_buttons", True)),
            thermal_vents=bool(arguments.get("thermal_vents", True)),
            forbid_cutout=bool(arguments.get("forbid_cutout", False)),
            forbid_part_swap=bool(arguments.get("forbid_part_swap", False)),
        )
        return {
            "ok": True,
            "ir_path": str(Path(arguments["out_ir_path"]).resolve().as_posix()),
            "step_path": ir.step_path,
            "project_name": ir.project_name,
            "board": {
                "width_mm": ir.board.width_mm,
                "height_mm": ir.board.height_mm,
                "thickness_mm": ir.board.thickness_mm,
                "corner_radius_mm": ir.board.corner_radius_mm,
                "layers": ir.board.layers,
                "shape_kind": ir.board.shape_kind,
            },
            "calibration_rms_mm": ir.transform.rms_error_mm,
            "component_count": len(ir.components),
            "mounting_hole_count": len(ir.mounting_holes),
        }

    if name == "mechpcb_diagnose_feasibility_and_traps":
        from mechpcb.diagnostics import check_physical_feasibility, diagnose_assembly_traps
        from mechpcb.schema import MecadIR

        ir = MecadIR.load(arguments["ir_path"])
        if "max_external_height_mm" in arguments:
            ir.enclosure_params.max_external_height_mm = arguments["max_external_height_mm"]
        if "forbid_cutout" in arguments:
            ir.enclosure_params.forbid_cutout = bool(arguments["forbid_cutout"])
        if "forbid_part_swap" in arguments:
            ir.enclosure_params.forbid_part_swap = bool(arguments["forbid_part_swap"])
        if "thermal_vents" in arguments:
            ir.enclosure_params.thermal_vents = bool(arguments["thermal_vents"])
        if "fastening" in arguments:
            ir.enclosure_params.fastening = str(arguments["fastening"])

        feasibility = check_physical_feasibility(ir)
        traps = diagnose_assembly_traps(ir)
        return {
            "ok": True,
            "project_name": ir.project_name,
            "feasibility": feasibility,
            "assembly_traps": traps,
            "trap_count": len(traps),
        }

    if name == "mechpcb_generate_enclosure":
        from mechpcb.mcad_generator import generate_enclosure
        from mechpcb.schema import MecadIR

        ir = MecadIR.load(arguments["ir_path"])
        manifest = generate_enclosure(ir, arguments["out_dir"])
        return {"ok": True, **manifest}

    if name == "mechpcb_check_3d_collision":
        from mechpcb.interference_solver import evaluate_interferences
        from mechpcb.schema import MecadIR

        ir = MecadIR.load(arguments["ir_path"])
        report = evaluate_interferences(ir, arguments["mcad_dir"], arguments.get("out_report_path"))
        return {"ok": True, **report}

    if name == "mechpcb_apply_surgical_eco":
        from mechpcb.interference_solver import run_eco_remediation_loop

        return run_eco_remediation_loop(
            project_path=arguments["project_path"],
            ir_path=arguments["ir_path"],
            collision_report_path=arguments["collision_report_path"],
            out_dir=arguments["out_dir"],
        )

    if name == "mechpcb_pack_and_backfill":
        from mechpcb.deliverable_packager import backfill_3d_shell_to_eprj3, export_jlc_production_package
        from mechpcb.schema import MecadIR

        prod = export_jlc_production_package(arguments["project_path"], arguments["out_dir"])
        backfill = None
        if arguments.get("ir_path") and arguments.get("mcad_manifest_path"):
            ir = MecadIR.load(arguments["ir_path"])
            mcad_m = json.loads(Path(arguments["mcad_manifest_path"]).read_text(encoding="utf-8"))
            backfill = backfill_3d_shell_to_eprj3(arguments["project_path"], ir, mcad_m)
        return {"ok": prod["ok"], "production_package": prod, "shell_backfill": backfill}

    if name == "mechpcb_export_front_panel":
        from mechpcb.deliverable_packager import evaluate_jlc_ecosystem_readiness, export_jlc_acrylic_front_panel
        from mechpcb.schema import MecadIR

        ir = MecadIR.load(arguments["ir_path"])
        panel = export_jlc_acrylic_front_panel(ir, arguments["out_dir"])
        mcad_m_path = arguments.get("mcad_manifest_path")
        mcad_m = (
            json.loads(Path(mcad_m_path).read_text(encoding="utf-8"))
            if mcad_m_path and Path(mcad_m_path).is_file()
            else {"bottom_volume_mm3": 0.0, "top_volume_mm3": 0.0}
        )
        audit = evaluate_jlc_ecosystem_readiness(ir, mcad_m, front_panel=panel)
        return {"ok": True, "front_panel": panel, "jlc_ecosystem_audit": audit}

    if name == "mechpcb_run_closed_loop_pipeline":
        from mechpcb.interference_solver import run_full_pipeline

        return run_full_pipeline(
            project_path=arguments["project_path"],
            out_dir=arguments["out_dir"],
            max_external_height_mm=arguments.get("max_external_height_mm"),
            boss_od_mm=float(arguments.get("boss_od_mm", 6.0)),
            topology=str(arguments.get("topology", "standard")),
            tilt_deg=float(arguments.get("tilt_deg", 0.0)),
            fastening=str(arguments.get("fastening", "screw_boss")),
            cantilever_buttons=bool(arguments.get("cantilever_buttons", True)),
            thermal_vents=bool(arguments.get("thermal_vents", True)),
            forbid_cutout=bool(arguments.get("forbid_cutout", False)),
            forbid_part_swap=bool(arguments.get("forbid_part_swap", False)),
            pack_manufacture=bool(arguments.get("pack_manufacture", False)),
            backfill_shell=bool(arguments.get("backfill_shell", False)),
        )

    raise KeyError(f"Unknown MCP tool: {name}")


def handle_jsonrpc_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 request/notification and return a JSON-RPC response (or None for notifications)."""
    method = msg.get("method", "")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    # Notifications carry no `id` and expect no response
    if "id" not in msg:
        return None

    if method == "initialize":
        client_ver = str(params.get("protocolVersion") or "2024-11-05")
        negotiated = client_ver if client_ver in SUPPORTED_PROTOCOL_VERSIONS else "2024-11-05"
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": negotiated,
                "capabilities": {
                    "tools": {"listChanged": False},
                },
                "serverInfo": {
                    "name": "mechpcb-studio",
                    "version": __version__,
                },
                "instructions": (
                    "MechPCB Studio ECAD-MCAD 3D zero-interference co-design MCP server. "
                    "Use `mechpcb_extract_ir` -> `mechpcb_diagnose_feasibility_and_traps` -> "
                    "`mechpcb_generate_enclosure` -> `mechpcb_check_3d_collision` -> "
                    "`mechpcb_apply_surgical_eco` -> `mechpcb_pack_and_backfill` for step-by-step "
                    "engineering trade-off reasoning, or `mechpcb_run_closed_loop_pipeline` for turnkey delivery."
                ),
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}

    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}}

    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}

    if method == "tools/call":
        tool_name = str(params.get("name") or "")
        tool_args = params.get("arguments") or {}
        if not any(t["name"] == tool_name for t in MCP_TOOLS):
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": f"Unknown tool: {tool_name}"},
            }
        try:
            with contextlib.redirect_stdout(sys.stderr):
                payload = _call_tool(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(payload, indent=2, ensure_ascii=False),
                        }
                    ],
                    "isError": False,
                },
            }
        except Exception as exc:
            err_body = {
                "ok": False,
                "tool": tool_name,
                "error": str(exc),
                "traceback": traceback.format_exc(limit=5),
            }
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(err_body, indent=2, ensure_ascii=False),
                        }
                    ],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def _read_next_message(stream: BinaryIO) -> tuple[dict[str, Any] | None, bool]:
    """Read one JSON-RPC message from `stream`.

    Auto-detects standard MCP newline-delimited JSON (`{...}\\n`) as well as
    `Content-Length: N\\r\\n\\r\\n` framing. Returns `(parsed_dict_or_None_on_EOF, is_content_length_framed)`.
    """
    while True:
        first_line = stream.readline()
        if not first_line:
            return (None, False)
        stripped = first_line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith(b"content-length:"):
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = stream.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stream.read(length)
            if not body:
                return (None, True)
            return (json.loads(body.decode("utf-8")), True)
        return (json.loads(stripped.decode("utf-8")), False)


def _write_message(stream: BinaryIO, payload: dict[str, Any], framed: bool) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if framed:
        header = f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii")
        stream.write(header + raw)
    else:
        stream.write(raw + b"\n")
    stream.flush()


def build_mcp_client_config(repo_root: str | Path | None = None) -> dict[str, Any]:
    """Return a ready-to-paste `mcpServers` config snippet for Claude Code / Cursor / Antigravity / Trae."""
    root = Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[2]
    return {
        "mcpServers": {
            "mechpcb-studio": {
                "command": "uv",
                "args": ["--directory", root.as_posix(), "run", "mechpcb", "mcp"],
            }
        }
    }


def serve_stdio() -> int:
    """Run blocking MCP JSON-RPC 2.0 server over `sys.stdin.buffer` / `sys.stdout.buffer`."""
    in_buf = sys.stdin.buffer
    out_buf = sys.stdout.buffer
    while True:
        try:
            msg, framed = _read_next_message(in_buf)
        except Exception as exc:
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            _write_message(out_buf, err_resp, False)
            continue
        if msg is None:
            return 0
        resp = handle_jsonrpc_message(msg)
        if resp is not None:
            _write_message(out_buf, resp, framed)
