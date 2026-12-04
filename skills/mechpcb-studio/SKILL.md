---
name: mechpcb-studio
description: >-
  Closed-loop ECAD-MCAD 3D zero-interference co-design skill bridging JLCEDA Pro / EasyEDA Pro
  native CLI (`lceda-pro` + `.eprj3`) with OpenCASCADE B-rep solid modeling (`build123d`).
  Activate when designing 3D-printable/CNC enclosures for `.eprj3` PCBs, checking 3D board-to-case
  or cable-overmould collisions, or running reverse ECO component push & local PCB rerouting to
  resolve mechanical-electrical interference.
---

# MechPCB Studio — ECAD-MCAD Zero-Interference Co-Design Skill

Drive JLCEDA Pro (`lceda-pro` v4.1.70+ native CLI) and OpenCASCADE (`build123d`) in a deterministic closed loop so every `.eprj3` board ships with both a **0-DRC PCB design** and a **0.000 mm³-interference 3D enclosure**.

## Iron Rules

1. **Official Native CLI Only**: Always drive JLCEDA Pro via its official native desktop CLI (`lceda-pro` / `easyeda-pro` v4.1.70+) on pure-ASCII, space-free `.eprj3` folder projects. Never use legacy browser `run api gateway` extensions or third-party `easyeda-agent` daemons, and never close editor sessions where `origin == "user"`.
2. **Exact B-Rep Math Over Visual Guessing**: Never judge 3D fit by eyeballing 2D coordinates. Always run OpenCASCADE solid boolean intersections (`&`) across:
   - `(top_shell & bottom_shell)` — mated shell rabbet clearance;
   - `((top_shell | bottom_shell) & pcb_step_solid)` — true STEP assembly collision;
   - `((top_shell | bottom_shell) & component_envelopes)` — per-designator culprit attribution;
   - `((top_shell | bottom_shell | pcb_step_solid) & connector_plug_sweeps)` — external cable overmould insertion corridor (e.g., `12.8 × 7.0 mm` USB Type-C plug housing).
3. **Surgical Incremental ECO Only**: When resolving a 3D board-shell collision on the PCB side, preserve all unaffected components and copper traces. Only move the colliding designator(s), rip up only the track segments touching their pads, reconnect those nets cleanly, rebuild copper pours if present, and re-verify JLCEDA Pro native `pcb_Drc.checkDetailed()` (`DRC == 0`).

## Standard 4-Stage Closed-Loop CLI Workflow

Run from the `mechpcb-studio` repository root using `uv run mechpcb`:

```bash
# Stage 1: Extract ECAD mechanical IR + export native PCB.step + calibrate 2D(mil)<->3D(mm) transform
uv run mechpcb extract --project "<path/to/board_dir>" --out "<out_dir>/mecad_ir.json"

# Stage 2: Generate DFM-compliant parametric Top & Bottom 3D shells (.STEP mated + .STL print-oriented)
uv run mechpcb generate-shell --ir "<out_dir>/mecad_ir.json" --out-dir "<out_dir>/mcad"

# Stage 3: Run OpenCASCADE 3D boolean collision & plug-sweep check
uv run mechpcb check-collision --ir "<out_dir>/mecad_ir.json" --mcad-dir "<out_dir>/mcad" --out "<out_dir>/collision_report.json"

# Stage 4: If collision_volume_mm3 > 0, execute surgical ECO push + local reroute + native DRC + re-verify 0.000 mm3
uv run mechpcb solve-eco --project "<path/to/board_dir>" --ir "<out_dir>/mecad_ir.json" --collision "<out_dir>/collision_report.json" --out-dir "<out_dir>/eco_resolved"
```

Or execute the complete end-to-end verification and auto-remediation pipeline in one command:

```bash
uv run mechpcb pipeline --project "<path/to/board_dir>" --out-dir "<out_dir>"
```

## Deliverable Checklist

Before reporting completion to the user, confirm on disk:
- `mecad_ir.json` with calibrated 2D↔3D alignment (`rms_error_mm < 0.05`);
- `enclosure_bottom.stl`, `enclosure_top.stl` (support-free print orientation) and `enclosure_assembled.step` (mated in PCB STEP datum);
- Final `collision_report.json` proving `total_interference_mm3 == 0.0` and `plug_corridor_blocked == false`;
- Native JLCEDA Pro `DRC == 0` report on the `.eprj3` board;
- Isometric, exploded/open, and cross-section PNG verification renders plus `MECHPCB_REPORT.md`.
