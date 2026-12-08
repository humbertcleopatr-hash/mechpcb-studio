---
name: mechpcb-studio
description: >-
  Closed-loop ECAD-MCAD 3D zero-interference co-design skill bridging JLCEDA Pro / EasyEDA Pro
  native CLI (`lceda-pro` + `.eprj3`) with OpenCASCADE B-rep solid modeling (`build123d`).
  Activate when designing 3D-printable/CNC enclosures (standard, desktop tilted, flange-mount,
  cantilever buttons, OLED windows, thermal louvers) for `.eprj3` PCBs, checking 3D board-to-case
  or cable-overmould collisions, diagnosing assembly traps, guarding Z-height physical limits,
  backfilling 3D shells into JLCEDA Pro (`TPcbShell`), or exporting dual-platform production packs.
---

# MechPCB Studio (`v0.3.0`) — ECAD-MCAD Zero-Interference Co-Design Skill

Drive JLCEDA Pro (`lceda-pro` v4.1.70+ native CLI, verified on `v4.1.126`) and OpenCASCADE (`build123d`) in a deterministic closed loop so every `.eprj3` board ships with both a **0-ERC/0-DRC JLCPCB/SMT production package (`Gerber + BOM + CPL`)** and a **0.0000 mm³-interference 3D-printable/CNC enclosure (`STL + STEP` + full native `.epcb2` 3D Shell primitives + Sanweihou 3D print mass/cost estimate)**.

## Iron Rules

1. **Official Native CLI Only**: Always drive JLCEDA Pro via its official native desktop CLI (`lceda-pro` / `easyeda-pro` v4.1.70+) on pure-ASCII, space-free `.eprj3` folder projects. Never use legacy browser `run api gateway` extensions or third-party `easyeda-agent` daemons, and never close editor sessions where `origin == "user"`.
2. **Exact B-Rep Math Over Visual Guessing**: Never judge 3D fit by eyeballing 2D coordinates. Always run OpenCASCADE solid boolean intersections (`&`) across:
   - `(top_shell & bottom_shell)` — mated shell rabbet/snap clearance;
   - `((top_shell | bottom_shell) & pcb_step_solid)` — true STEP substrate fit;
   - `((top_shell | bottom_shell) & component_envelopes)` — per-designator culprit attribution;
   - `((top_shell | bottom_shell | pcb_step_solid) & connector_plug_sweeps)` — external cable overmould insertion corridor (e.g., `12.8 × 7.0 mm` USB Type-C plug housing with `1.65 mm` free tongue).
3. **Surgical Incremental ECO & Assembly Trap Auto-Remediation**: Preserve all unaffected components and copper traces. Automatically diagnose and remediate:
   - `boss_collar_interference` — push corner passive/component along obstacle-clear vector + dogleg local reroute;
   - `TRAP_RECESSED_CONNECTOR` — push overly-inset USB-C/edge connector to `0.15 mm` edge inset + local reroute;
   - `TRAP_EDGE_STARVED_HOLE` — switch fastening to `hybrid`/`snap_fit` with conformal trimmed boss;
   - `TRAP_SEALED_THERMAL_HOTSPOT` — cut top convection louver grilles above `>= 500 mW` power ICs;
   - `ceiling_height_interference` (under tight `--max-height`) — cut conformal top skylight (`--forbid-cutout` off) or swap tall unlocked component to LCSC in-stock low-profile SMD alternative (`--forbid-cutout` on, `--forbid-part-swap` off);
   - **Transactional `.epcb2` Rollback & MCAD Fallback**: snapshot `.epcb2` prior to ECO; if dense traces prevent `pcb_Drc == 0`, atomically restore `.epcb2` and trim MCAD boss collar (`boss_dcut_keepout_targets`);
   - Always re-verify JLCEDA Pro native `sch_Drc == 0` (ERC) + physical `pcb_Drc == 0` (DRC) and OpenCASCADE `total_interference_mm3 == 0.0`.
4. **Physical Impossibility Mathematical Guard**: Before emitting CAD solids under `--max-height`, prove Z-stackup feasibility (`wall_bot + clear_bot + pcb_t + H_max + airgap + wall_top <= H_target`). When contradictory constraints (`--forbid-cutout --forbid-part-swap`) make the target physically impossible, **refuse to emit clipping fake CAD** and output `feasibility_check.json` + `MECHPCB_REPORT.md` with 3 quantified engineering trade-off plans.

## Standard CLI Workflow

Run from the `mechpcb-studio` repository root using `uv run mechpcb`:

```bash
# End-to-end closed loop (Standard / Desktop Tilted / Flange Mount + Dual Production Pack + EDA Shell Backfill)
uv run mechpcb pipeline \
  --project "<path/to/board_dir>" \
  --out-dir "<out_dir>" \
  --topology desktop_tilt \
  --tilt-deg 25 \
  --pack-manufacture \
  --backfill-shell

# Abnormal / Impossibility Guard verification
uv run mechpcb pipeline \
  --project "<path/to/board_dir>" \
  --out-dir "<out_dir>" \
  --max-height 6.0 \
  --forbid-cutout \
  --forbid-part-swap

# Standardized 4-scenario multi-model compatibility evaluation & auto-archiver
uv run mechpcb eval-vendor \
  --vendor "<VendorName>" \
  --model "<ExactModelAndVersion>" \
  --host "<AgentHostName>"
```

Individual modular subcommands (`extract`, `generate-shell`, `check-collision`, `solve-eco`, `pack-manufacture`, `build-dashboard`, `mcp`) can also be invoked independently for step-by-step inspection.

## Dual-Mode MCP Server Integration (`mechpcb mcp`)

Agent hosts supporting the Model Context Protocol (Claude Code, Cursor, Google Antigravity, Trae, Doubao Work, JLCEDA Agent) can also connect directly via `stdio` JSON-RPC 2.0 (`uv run mechpcb mcp --print-config` prints the host config) to call fine-grained reasoning tools: `mechpcb_doctor`, `mechpcb_extract_ir`, `mechpcb_diagnose_feasibility_and_traps`, `mechpcb_generate_enclosure`, `mechpcb_check_3d_collision`, `mechpcb_apply_surgical_eco`, `mechpcb_pack_and_backfill`, and `mechpcb_run_closed_loop_pipeline`.

## Benchmark Test Suite (For Multi-Model Compatibility Verification)

1. **Case 01 (`examples/case01_555_breathing`) — Normal Sample 2**: Corner passive `C2` 3D boss collision (`0.7755 mm³`) → automatic `lceda-pro` surgical ECO push & dogleg reroute → `0.0000 mm³` & `DRC = 0`.
2. **Case 02 (`examples/case02_oled_control_panel`) — Normal Sample 1**: `R3.0 mm` rounded-corner OLED + dual tactile buttons + USB-C + AMS1117 control panel → `25°` tilted desktop shell with 3D-printed cantilever buttons, stepped OLED bezel, thermal louvers, `TPcbShell` backfill, and `Gerber + BOM + CPL + STL + STEP` dual production packs (`0.0000 mm³`, `DRC = 0`).
3. **Case 03 (`examples/case03_trap_diagnosis_and_guard`) — Abnormal Samples 1 & 2**:
   - `subcase_a_traps`: Multi-trap board (USB-C recessed `4.24 mm`, `MH1` edge-starved `2.54 mm`, `TP4056` `950 mW` unvented) → full diagnosis + auto-push `J1` to edge + hybrid snap-fit + thermal louvers → `0.0000 mm³` & `DRC = 0`.
   - `subcase_b_height_guard`: `6.50 mm` locked connector inside `6.00 mm` max closed shell → mathematical Z-stackup proof (`REJECTED_PHYSICAL_IMPOSSIBILITY`) + 3 quantified trade-off plans.
4. **Real-World Open-Source Complex Hardware Showcase (`examples/oshwhub_real_world_showcase/`)**:
   - `prompt-badge-4layer` (official 4-layer 295-component 32×8 LED matrix badge), `minekey-keypad` (4-layer 59-component 18° tilted mechanical keypad with 11 Kailh hot-swap cutouts + EC11 encoder), `focus-bar-timer` (25° tilted 61-component LED bar timer), and `buddy-esp32c3` (compact dual-sided ESP32-C3 gadget) — all verified at `0.0000 mm³` interference with full native `.epcb2` 3D shell synthesis (`TPcbShell` + `TPcbBoss` + `TPcbCrease` + `TPcbShellEntity`).
