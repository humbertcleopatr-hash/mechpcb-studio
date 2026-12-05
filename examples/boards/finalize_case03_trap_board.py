"""Finalize `trap-control-board.eprj3` with 3D heights, bottom GND pour, native DRC check, and 2D renders."""
from __future__ import annotations

import base64
import json
from pathlib import Path

from mechpcb.lceda_driver import LCEDADriver

PROJ_DIR = Path("D:/jlc-contest/03-mechpcb-studio/examples/boards/trap-control-board")
EPRJ3 = PROJ_DIR / "trap-control-board.eprj3"
EXPORTS = PROJ_DIR / "exports"
EXPORTS.mkdir(parents=True, exist_ok=True)

HEIGHTS = {
    "J1": "3.2mm", "J2": "6.5mm", "SW1": "5.0mm",
    "U1": "1.75mm", "U2": "1.75mm", "Q1": "1.1mm",
    "D1": "0.9mm", "D2": "0.9mm",
    "C1": "0.95mm", "C2": "0.95mm", "C3": "1.25mm", "C4": "0.85mm",
    "R1": "0.6mm", "R2": "0.6mm", "R3": "0.6mm", "R4": "0.6mm", "R5": "0.6mm", "R6": "0.6mm", "R7": "0.6mm",
    "MH1": "0mm", "MH2": "0mm", "MH3": "0mm", "MH4": "0mm",
}

JS_FINALIZE = r"""
async function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }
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

try { await eda.dmt_Project.waitForReady(); } catch (e) {}

let pcbs = [];
for (let i = 0; i < 30 && (!pcbs || !pcbs.length); i++) {
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
  if (!pcbs || !pcbs.length) await sleep(400);
}
const pcbTab = await eda.dmt_EditorControl.openDocument(pcbs[0].uuid);
await sleep(1000);

const heights = __CLI__.args.heights || {};
const comps = await eda.pcb_PrimitiveComponent.getAll();
for (const c of comps) {
  const des = c.getState_Designator();
  if (heights[des] !== undefined) {
    const id = c.getState_PrimitiveId();
    const other = (c.getState_OtherProperty ? c.getState_OtherProperty() : {}) || {};
    await eda.pcb_PrimitiveComponent.modify(id, {
      otherProperty: Object.assign({}, other, {
        'Height': heights[des],
        '3D Model Height': heights[des],
        'Stand-off Height': '0mm'
      })
    });
  }
}

const pours = await eda.pcb_PrimitivePour.getAll();
if (!pours || pours.length === 0) {
  const poly = eda.pcb_MathPolygon.createPolygon(['R', 30, 1370, 2120, 1340, 0, 0]);
  await eda.pcb_PrimitivePour.create('GND', 2, poly, 'solid', false, 'GND_BOT', 1, 8, false);
}
await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await sleep(1000);
await eda.pcb_Document.save();
await sleep(1000);

const rawDrc = await eda.pcb_Drc.check(true, false, true);
const physical = [];
if (Array.isArray(rawDrc)) {
  for (const cat of rawDrc) {
    if (cat && cat.name === 'Netlist Error') continue;
    for (const sub of (cat.list || [])) {
      for (const item of (sub.list || [])) {
        physical.push({ category: cat.name, sub: sub.name, errorType: item.errorType, objs: [item.obj1, item.obj2] });
      }
    }
  }
}

try { await eda.pcb_Document.zoomToBoardOutline(); } catch (e) {}
await sleep(600);
const pcbPng = await fileToB64(await eda.dmt_EditorControl.getCurrentRenderedAreaImage(pcbTab));

return {
  compCount: comps.length,
  physicalDrcCount: physical.length,
  physicalDrc: physical.slice(0, 10),
  pcbPng
};
"""


def main() -> None:
    drv = LCEDADriver()
    with drv.open_session(EPRJ3, headless=True) as sess:
        res = sess.invoke(JS_FINALIZE, args={"heights": HEIGHTS}, timeout_ms=150000)

    if res.get("pcbPng") and res["pcbPng"].get("base64"):
        (EXPORTS / "pcb_before_eco.png").write_bytes(base64.b64decode(res["pcbPng"]["base64"]))
        res["pcbPng"]["base64"] = "<saved>"

    print("Finalize Case 03 trap board result:", json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
