"""Finalize `oled-control-panel.eprj3` with R3.0mm rounded corners, 3D heights, bottom GND pour, native DRC check, and 2D renders."""
from __future__ import annotations

import base64
import json
from pathlib import Path

from mechpcb.lceda_driver import LCEDADriver

PROJ_DIR = Path("D:/jlc-contest/03-mechpcb-studio/examples/boards/oled-control-panel")
EPRJ3 = PROJ_DIR / "oled-control-panel.eprj3"
EPCB2 = PROJ_DIR / "pcb" / "PCB1.epcb2"
EXPORTS = PROJ_DIR / "exports"
EXPORTS.mkdir(parents=True, exist_ok=True)

HEIGHTS = {
    "J1": "3.2mm", "U1": "1.8mm", "U2": "1.75mm", "OLED1": "4.2mm",
    "SW1": "5.0mm", "SW2": "5.0mm", "D1": "0.8mm",
    "C1": "0.9mm", "C2": "0.9mm", "C3": "0.9mm",
    "R1": "0.6mm", "R2": "0.6mm", "R3": "0.6mm", "R4": "0.6mm", "R5": "0.6mm",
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

let pages = [];
for (let i = 0; i < 30 && (!pages || !pages.length); i++) {
  pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
  if (!pages || !pages.length) await sleep(400);
}
await eda.dmt_EditorControl.openDocument(pages[0].uuid);
await sleep(800);
const schDrc = await eda.sch_Drc.check(true, false, true);
const schPng = await fileToB64(await eda.sch_ManufactureData.getPngFile('P1'));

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
  const poly = eda.pcb_MathPolygon.createPolygon(['R', 35, 1615, 2290, 1580, 0, 95]);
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
  schDrcCount: Array.isArray(schDrc) ? schDrc.length : schDrc,
  physicalDrcCount: physical.length,
  physicalDrc: physical.slice(0, 10),
  schPng,
  pcbPng
};
"""


def main() -> None:
    raw = EPCB2.read_text(encoding="utf-8")
    for old in ('"path":["R",0,1650,2360,1650,0,0,118.11]', '"path":["R",0,1650,2360,1650,0,0]'):
        if old in raw:
            raw = raw.replace(old, '"path":["R",0,1650,2360,1650,0,118.11]', 1)
            EPCB2.write_text(raw, encoding="utf-8")
            print("Updated PCB1.epcb2 board outline to 7-element R3.0mm rounded rectangle.")

    drv = LCEDADriver()
    with drv.open_session(EPRJ3, headless=True) as sess:
        res = sess.invoke(JS_FINALIZE, args={"heights": HEIGHTS}, timeout_ms=150000)

    if res.get("schPng") and res["schPng"].get("base64"):
        (EXPORTS / "ecad_schematic.png").write_bytes(base64.b64decode(res["schPng"]["base64"]))
        res["schPng"]["base64"] = "<saved>"
    if res.get("pcbPng") and res["pcbPng"].get("base64"):
        (EXPORTS / "ecad_pcb.png").write_bytes(base64.b64decode(res["pcbPng"]["base64"]))
        res["pcbPng"]["base64"] = "<saved>"

    print("Finalize result:", json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
