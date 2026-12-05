"""Module 4B (`deliverable_packager`): Dual-ecosystem production packager
(JLCPCB Gerber + BOM + PickAndPlace CPL + 3D Shell `.epcb2` & Personal Library Backfill).

Strictly uses official native JLCEDA Pro (`lceda-pro` v4.1.70+) CLI APIs.
"""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

from mechpcb.lceda_driver import LCEDADriver
from mechpcb.schema import MecadIR, mm_to_mil


JS_EXPORT_MANUFACTURE_PACK = r"""
async function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
try { await eda.dmt_Project.waitForReady(); } catch (e) {}

let pcbs = [];
for (let i = 0; i < 30 && (!Array.isArray(pcbs) || !pcbs.length); i++) {
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
  if (!pcbs || !pcbs.length) await sleep(500);
}
if (!pcbs || !pcbs.length) throw new Error('No PCB document found in project');
await eda.dmt_EditorControl.openDocument(pcbs[0].uuid);
await sleep(1200);

async function fileToB64(f) {
  if (!f) return null;
  const buf = new Uint8Array(await f.arrayBuffer());
  let bin = '';
  const CH = 0x8000;
  for (let i = 0; i < buf.length; i += CH) {
    bin += String.fromCharCode.apply(null, buf.subarray(i, i + CH));
  }
  return { name: f.name || null, size: f.size, base64: btoa(bin) };
}

const gerber = await eda.pcb_ManufactureData.getGerberFile('Gerber');
const bomXlsx = await eda.pcb_ManufactureData.getBomFile('BOM', 'xlsx');
const bomCsv = await eda.pcb_ManufactureData.getBomFile('BOM', 'csv');
const cplXlsx = await eda.pcb_ManufactureData.getPickAndPlaceFile('PickAndPlace', 'xlsx', 'mm');
const cplCsv = await eda.pcb_ManufactureData.getPickAndPlaceFile('PickAndPlace', 'csv', 'mm');

return {
  gerber: await fileToB64(gerber),
  bomXlsx: await fileToB64(bomXlsx),
  bomCsv: await fileToB64(bomCsv),
  cplXlsx: await fileToB64(cplXlsx),
  cplCsv: await fileToB64(cplCsv)
};
"""


JS_REGISTER_3D_SHELL_IN_LIBRARY = r"""
async function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
try { await eda.dmt_Project.waitForReady(); } catch (e) {}

let pcbs = [];
for (let i = 0; i < 30 && (!Array.isArray(pcbs) || !pcbs.length); i++) {
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
  if (!pcbs || !pcbs.length) await sleep(500);
}
if (pcbs && pcbs.length) {
  await eda.dmt_EditorControl.openDocument(pcbs[0].uuid);
  await sleep(1000);
}

// 1. Register generated STL/STEP into Personal 3D Model Library if available
let modelUuids = [];
let personalLibUuid = null;
try {
  personalLibUuid = await eda.lib_LibrariesList.getPersonalLibraryUuid();
  if (personalLibUuid && __CLI__.args.stlBase64) {
    const bin = atob(__CLI__.args.stlBase64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const blob = new Blob([bytes], { type: 'model/stl' });
    const res = await eda.lib_3DModel.create(personalLibUuid, blob, [], 'mm');
    if (Array.isArray(res)) modelUuids = res;
  }
} catch (e) {
  // Personal library optional in unauthenticated half-offline sessions
}

// 2. Verify native 3D Shell preview export after TPcbShell injection
let nativeShellStepSize = 0;
try {
  const sf = await eda.pcb_ManufactureData.get3DShellFile('Native_Preview_Shell', 'step');
  if (sf) nativeShellStepSize = sf.size;
} catch (e) {}

return {
  personalLibUuid,
  registered3DModelUuids: modelUuids,
  nativeShellStepSize
};
"""


def _decode_jlc_csv_bytes(raw: bytes) -> str:
    """Transcode JLCEDA Pro UTF-16LE BOM/CPL bytes into clean UTF-8 text."""
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    return raw.decode("utf-8", errors="replace")


def export_jlc_production_package(
    project_path: str | Path,
    out_dir: str | Path,
    cli_executable: str | None = None,
) -> dict[str, Any]:
    """Export official JLCPCB/SMT production package (`Gerber.zip`, `BOM`, `PickAndPlace CPL`)."""
    drv = LCEDADriver(cli_executable)
    eprj3_file = drv.find_eprj3(project_path)
    prod_dir = Path(out_dir).resolve()
    prod_dir.mkdir(parents=True, exist_ok=True)

    with drv.open_session(eprj3_file, headless=True) as sess:
        res = sess.invoke(JS_EXPORT_MANUFACTURE_PACK, timeout_ms=180000)

    written: dict[str, str] = {}
    sizes: dict[str, int] = {}

    if res.get("gerber") and res["gerber"].get("base64"):
        raw = base64.b64decode(res["gerber"]["base64"])
        p = prod_dir / "Gerber_JLCPCB.zip"
        p.write_bytes(raw)
        written["gerber_zip"] = p.as_posix()
        sizes["gerber_zip_bytes"] = len(raw)

    if res.get("bomXlsx") and res["bomXlsx"].get("base64"):
        raw = base64.b64decode(res["bomXlsx"]["base64"])
        p = prod_dir / "BOM_JLCSMT.xlsx"
        p.write_bytes(raw)
        written["bom_xlsx"] = p.as_posix()
        sizes["bom_xlsx_bytes"] = len(raw)

    if res.get("bomCsv") and res["bomCsv"].get("base64"):
        raw = base64.b64decode(res["bomCsv"]["base64"])
        p = prod_dir / "BOM_JLCSMT.csv"
        p.write_text(_decode_jlc_csv_bytes(raw), encoding="utf-8-sig")
        written["bom_csv"] = p.as_posix()

    if res.get("cplXlsx") and res["cplXlsx"].get("base64"):
        raw = base64.b64decode(res["cplXlsx"]["base64"])
        p = prod_dir / "CPL_PickAndPlace_mm.xlsx"
        p.write_bytes(raw)
        written["cpl_xlsx"] = p.as_posix()
        sizes["cpl_xlsx_bytes"] = len(raw)

    if res.get("cplCsv") and res["cplCsv"].get("base64"):
        raw = base64.b64decode(res["cplCsv"]["base64"])
        p = prod_dir / "CPL_PickAndPlace_mm.csv"
        p.write_text(_decode_jlc_csv_bytes(raw), encoding="utf-8-sig")
        written["cpl_csv"] = p.as_posix()

    return {"ok": "gerber_zip" in written, "files": written, "sizes": sizes}


def backfill_3d_shell_to_eprj3(
    project_path: str | Path,
    ir: MecadIR,
    mcad_manifest: dict[str, Any],
    cli_executable: str | None = None,
) -> dict[str, Any]:
    """Inject a compliant `TPcbShell` (`shellType: "T&B"`) record into `.epcb2` so JLCEDA Pro's
    native 3D Shell viewer displays the enclosure synchronously alongside the PCB, and copy the
    OpenCASCADE `.STEP` assembly into `<project>/3d_shell/` + Personal 3D Library.
    """
    drv = LCEDADriver(cli_executable)
    eprj3_file = drv.find_eprj3(project_path)
    proj_dir = eprj3_file.parent
    epcb2_files = sorted((proj_dir / "pcb").glob("*.epcb2"))
    if not epcb2_files:
        raise FileNotFoundError(f"No .epcb2 found in {(proj_dir / 'pcb').as_posix()}")
    epcb2_path = epcb2_files[0]

    # Copy exact OpenCASCADE STEP/STL enclosure into `<project>/3d_shell/`
    shell_bundle_dir = proj_dir / "3d_shell"
    shell_bundle_dir.mkdir(parents=True, exist_ok=True)
    for key in ("assembled_step", "bottom_step", "top_step", "bottom_print_stl", "top_print_stl"):
        src_p = Path(mcad_manifest.get(key, ""))
        if src_p.is_file():
            (shell_bundle_dir / src_p.name).write_bytes(src_p.read_bytes())

    # Compute TPcbShell parameters in mil (matching `lceda-pro doc format --class-name TPcbShell`)
    ep = ir.enclosure_params
    st = mcad_manifest["stackup"]
    margin_mm = ep.clearance_xy_mm + ep.wall_mm
    min_x_mil = round(mm_to_mil(ir.board.min_x_mm - margin_mm), 3)
    max_y_mil = round(mm_to_mil(ir.board.max_y_mm + margin_mm), 3)
    out_w_mil = round(mm_to_mil(ir.board.width_mm + 2.0 * margin_mm), 3)
    out_h_mil = round(mm_to_mil(ir.board.height_mm + 2.0 * margin_mm), 3)
    corner_r_mil = round(mm_to_mil(ep.outer_fillet_r_mm), 3)

    shell_h_mil = round(mm_to_mil(st["outer_height_mm"]), 3)
    bot_inner_mil = round(mm_to_mil(ep.bottom_clearance_mm), 3)
    bot_h_mil = round(mm_to_mil(st["split_z_mm"] - st["ext_z0_mm"]), 3)
    top_inner_mil = round(mm_to_mil(st["top_ceil_z_mm"] - st["split_z_mm"]), 3)
    pcb_h_mil = round(mm_to_mil(ep.bottom_clearance_mm + ep.wall_mm), 3)
    wall_mil = round(mm_to_mil(ep.wall_mm), 3)

    shell_id = hashlib.md5(f"mechpcb-shell-{ir.project_name}".encode("utf-8")).hexdigest()[:16]
    raw_lines = epcb2_path.read_text(encoding="utf-8", errors="replace").splitlines()

    # Remove any previous SHELL record with our id or any stale SHELL record, find max ticket
    filtered_lines: list[str] = []
    max_ticket = 200
    for ln in raw_lines:
        s = ln.strip()
        if not s:
            continue
        sep = s.find("||")
        if sep > 0:
            try:
                hd = json.loads(s[:sep])
                if isinstance(hd.get("ticket"), int) and hd["ticket"] > max_ticket:
                    max_ticket = hd["ticket"]
                if hd.get("type") == "SHELL":
                    continue
            except Exception:
                pass
        filtered_lines.append(s)

    # Ensure previous last line has trailing `|` before appending our new final record
    if filtered_lines and not filtered_lines[-1].endswith("|"):
        filtered_lines[-1] = filtered_lines[-1] + "|"

    shell_head = json.dumps({"type": "SHELL", "ticket": max_ticket + 1, "id": shell_id}, separators=(",", ":"))
    shell_body = json.dumps(
        {
            "partitionId": "",
            "groupId": 0,
            "locked": False,
            "zIndex": -1,
            "shellType": "T&B",
            "shellHeight": shell_h_mil,
            "pcbHeight": pcb_h_mil,
            "strokeWidth": 6,
            "path": [["R", min_x_mil, max_y_mil, out_w_mil, out_h_mil, 0, 0, corner_r_mil]],
            "thickness": wall_mil,
            "bottomHeight": bot_h_mil,
            "topInnerHeight": top_inner_mil,
            "bottomInnerHeight": bot_inner_mil,
        },
        separators=(",", ":"),
    )
    # Per format-reference.md: every line ends with `|` EXCEPT the very last line of `.epcb2`!
    filtered_lines.append(f"{shell_head}||{shell_body}")
    epcb2_path.write_text("\n".join(filtered_lines), encoding="utf-8")

    # Verify inside headless JLCEDA Pro session and import STL into Personal 3D Library
    stl_b64 = ""
    bot_stl_p = Path(mcad_manifest.get("bottom_print_stl", ""))
    if bot_stl_p.is_file() and bot_stl_p.stat().st_size < 1_500_000:
        stl_b64 = base64.b64encode(bot_stl_p.read_bytes()).decode("ascii")

    with drv.open_session(eprj3_file, headless=True) as sess:
        verify_res = sess.invoke(
            JS_REGISTER_3D_SHELL_IN_LIBRARY,
            args={"stlBase64": stl_b64},
            timeout_ms=120000,
        )

    return {
        "ok": True,
        "shell_record_id": shell_id,
        "epcb2_path": epcb2_path.as_posix(),
        "project_3d_shell_dir": shell_bundle_dir.as_posix(),
        **verify_res,
    }
