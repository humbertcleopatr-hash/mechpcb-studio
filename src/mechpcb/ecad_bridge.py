"""Module 1 (`ecad_bridge`): JLCEDA Pro `.eprj3` mechanical feature extractor,
2D(mil) <-> 3D STEP(mm) coordinate frame calibrator, and surgical reverse ECO engine.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from typing import Any

from build123d import import_step

from mechpcb.lceda_driver import LCEDADriver
from mechpcb.schema import (
    BoardOutlineSpec,
    ComponentSpec,
    EnclosureParams,
    MecadIR,
    MountingHoleSpec,
    Transform2DTo3D,
    mil_to_mm,
    mm_to_mil,
)


# Conservative IPC nominal heights (mm) used when a component has no explicit Height attr
NOMINAL_HEIGHTS_MM: dict[str, float] = {
    "usb_c": 3.20,
    "oled_display": 4.20,
    "connector": 6.50,
    "button": 5.00,
    "power_ic": 1.75,
    "ic": 1.75,
    "transistor": 1.10,
    "led": 0.90,
    "capacitor": 0.95,
    "resistor": 0.60,
    "mounting_hole": 0.0,
    "other": 1.50,
}

# LCSC in-stock low-profile SMD replacement heights (mm) when height compression is requested
LOW_PROFILE_ALTERNATIVES_MM: dict[str, float] = {
    "connector": 2.00,   # Right-angle / SMD wafer connector (2.0 mm vs 6.5 mm vertical header)
    "capacitor": 0.85,   # Low-profile MLCC / SMD tantalum
    "button": 2.50,      # Ultra-thin SMD tactile switch (3x4x2.5 mm)
}


@dataclass
class ECOMoveSpec:
    designator: str
    dx_mm: float
    dy_mm: float
    reason: str = ""


def _parse_container_records(file_path: Path) -> list[list[tuple[dict[str, Any], dict[str, Any]]]]:
    """Split a `.epcb2` / `.esch2` container into DOCHEAD-delimited documents."""
    docs: list[list[tuple[dict[str, Any], dict[str, Any]]]] = []
    current: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for raw_line in file_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        sep_idx = line.find("||")
        if sep_idx < 0:
            continue
        head_str = line[:sep_idx]
        rest = line[sep_idx + 2 :]
        if rest.endswith("|"):
            rest = rest[:-1]
        try:
            head = json.loads(head_str)
        except json.JSONDecodeError:
            continue
        body: dict[str, Any] = {}
        if rest.strip():
            try:
                parsed_body = json.loads(rest)
                if isinstance(parsed_body, dict):
                    body = parsed_body
            except json.JSONDecodeError:
                body = {}
        if head.get("type") == "DOCHEAD":
            if current:
                docs.append(current)
            current = [(head, body)]
        else:
            current.append((head, body))
    if current:
        docs.append(current)
    return docs


def _parse_polyline_bbox_mil(path_arr: list[Any]) -> tuple[float, float, float, float, float, list[list[float]]]:
    """Return `(min_x, min_y, max_x, max_y, corner_r, vertices)` in mil from an `.epcb2` path."""
    if not path_arr:
        return (0.0, 0.0, 0.0, 0.0, 0.0, [])
    # Nested ring `[["R", ...]]` -> unwrap outer ring
    if isinstance(path_arr[0], list):
        path_arr = path_arr[0]
    if not path_arr:
        return (0.0, 0.0, 0.0, 0.0, 0.0, [])

    if path_arr[0] == "R" and len(path_arr) >= 5:
        # Anchor (x, y) is min-x, max-y; h extends toward -y!
        # Per official `TPcbSinglePolygon` (v3/v4): `["R", x, y, width, height, rot, cornerRadius]` (7 elements, index 6 = cornerRadius)
        rx0 = float(path_arr[1])
        ry0 = float(path_arr[2])
        rw = float(path_arr[3])
        rh = float(path_arr[4])
        if len(path_arr) == 7 and isinstance(path_arr[6], (int, float)):
            corner_r = float(path_arr[6])
        elif len(path_arr) >= 8 and isinstance(path_arr[7], (int, float)):
            corner_r = float(path_arr[7])
        else:
            corner_r = 0.0
        min_x, max_x = rx0, rx0 + rw
        min_y, max_y = ry0 - rh, ry0
        verts = [[min_x, min_y], [max_x, min_y], [max_x, max_y], [min_x, max_y]]
        return (min_x, min_y, max_x, max_y, corner_r, verts)

    if path_arr[0] == "CIRCLE" and len(path_arr) >= 4:
        cx, cy, r = float(path_arr[1]), float(path_arr[2]), abs(float(path_arr[3]))
        return (cx - r, cy - r, cx + r, cy + r, r, [])

    # Polyline: numeric coordinate pairs interspersed with "L" / "ARC..."
    nums: list[float] = []
    pts: list[list[float]] = []
    for tok in path_arr:
        if isinstance(tok, (int, float)):
            nums.append(float(tok))
            if len(nums) == 2:
                pts.append([nums[0], nums[1]])
                nums = []
        else:
            nums = []
    if not pts:
        return (0.0, 0.0, 0.0, 0.0, 0.0, [])
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys), 0.0, pts)


def _classify_component(designator: str, package: str, value: str, drill_mm: float, pad_count: int) -> str:
    des = (designator or "").upper()
    pkg = (package or "").upper()
    val = (value or "").upper()
    if des.startswith(("MH", "H")) or ("MOUNT" in pkg) or (pad_count == 1 and drill_mm >= 1.8):
        return "mounting_hole"
    if "OLED" in pkg or "OLED" in val or "SSD1306" in val or "LCD" in val or des.startswith(("OLED", "LCD", "DISP")):
        return "oled_display"
    if "USB-C" in pkg or "TYPE-C" in pkg or "USB_C" in pkg or "USB-C" in val:
        return "usb_c"
    if des.startswith(("SW", "KEY", "BTN")) or "SW_" in pkg or "TACT" in pkg:
        return "button"
    if des.startswith(("LED",)) or "LED" in pkg:
        return "led"
    if des.startswith("D") and ("LED" in val or "CHRG" in val or "BREATH" in val or "PWR" in val or "STAT" in val):
        return "led"
    if des.startswith(("J", "CN", "P")) or "HDR" in pkg or "CONN" in pkg:
        return "connector"
    if any(k in val or k in pkg for k in ("TP4056", "AMS1117", "LDO", "BUCK", "MP1584", "SY8089", "SOT223")):
        return "power_ic"
    if des.startswith("U"):
        return "ic"
    if des.startswith("Q"):
        return "transistor"
    if des.startswith("C"):
        return "capacitor"
    if des.startswith("R"):
        return "resistor"
    return "other"


def _estimate_power_mw(category: str, package: str, value: str, explicit_mw: Any) -> float:
    if explicit_mw is not None:
        try:
            return float(str(explicit_mw).lower().replace("mw", "").strip())
        except ValueError:
            pass
    val = (value or "").upper()
    pkg = (package or "").upper()
    if "TP4056" in val or "TP4056" in pkg:
        return 950.0  # ~0.95W linear charging dissipation at 5V->3.7V @ 580mA
    if "AMS1117" in val or "SOT223" in pkg:
        return 850.0
    if category == "power_ic":
        return 750.0
    return 0.0


def _screw_standard_from_drill(drill_mm: float) -> str:
    if drill_mm < 2.45:
        return "M2"
    if drill_mm < 2.95:
        return "M2.5"
    if drill_mm < 3.60:
        return "M3"
    return "M4"


def _parse_height_mm(raw_val: Any, fallback_mm: float) -> float:
    if raw_val is None:
        return fallback_mm
    s = str(raw_val).strip().lower()
    if not s:
        return fallback_mm
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)", s)
    if not m:
        return fallback_mm
    num = float(m.group(1))
    if "mil" in s:
        return mil_to_mm(num)
    return num


def _rotate_bbox_mil(
    min_x: float, min_y: float, max_x: float, max_y: float, angle_deg: float
) -> tuple[float, float]:
    """Return `(span_x_mil, span_y_mil)` of a local bbox rotated CCW by `angle_deg`."""
    rad = math.radians(angle_deg % 360.0)
    c, s = abs(math.cos(rad)), abs(math.sin(rad))
    w = max_x - min_x
    h = max_y - min_y
    return (w * c + h * s, w * s + h * c)


JS_SYNC_AND_EXPORT_STEP = r"""
async function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
try { await eda.dmt_Project.waitForReady(); } catch (e) {}

let pcbs = [];
for (let i = 0; i < 30 && (!Array.isArray(pcbs) || !pcbs.length); i++) {
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
  if (!pcbs || !pcbs.length) await sleep(500);
}
if (!pcbs || !pcbs.length) throw new Error('No PCB document found in .eprj3');
await eda.dmt_EditorControl.openDocument(pcbs[0].uuid);
await sleep(1000);

const defaultHeights = __CLI__.args.defaultHeights || {};
const comps = await eda.pcb_PrimitiveComponent.getAll();
let modifiedAny = false;
const liveComps = [];

for (const c of comps) {
  const id = c.getState_PrimitiveId();
  const des = c.getState_Designator();
  const other = (c.getState_OtherProperty ? c.getState_OtherProperty() : {}) || {};
  let h = other['Height'] || other['3D Model Height'] || '';
  if (!h && defaultHeights[des]) {
    h = defaultHeights[des];
    await eda.pcb_PrimitiveComponent.modify(id, {
      otherProperty: Object.assign({}, other, {
        'Height': h,
        '3D Model Height': h,
        'Stand-off Height': other['Stand-off Height'] || '0mm'
      })
    });
    modifiedAny = true;
  }
  const cNow = modifiedAny ? await eda.pcb_PrimitiveComponent.get(id) : c;
  liveComps.push({
    id,
    designator: des,
    x: cNow.getState_X(),
    y: cNow.getState_Y(),
    rotation: cNow.getState_Rotation(),
    layer: cNow.getState_Layer(),
    locked: cNow.getState_PrimitiveLock ? !!cNow.getState_PrimitiveLock() : false,
    otherProperty: cNow.getState_OtherProperty ? cNow.getState_OtherProperty() : other
  });
}

if (modifiedAny) {
  await eda.pcb_Document.save();
  await sleep(800);
}

const stepFile = await eda.pcb_ManufactureData.get3DFile(
  'mechpcb_board_3d',
  'step',
  ['Component Model'],
  'Outfit',
  true
);
if (!stepFile) throw new Error('pcb_ManufactureData.get3DFile returned empty file');

const buf = new Uint8Array(await stepFile.arrayBuffer());
let bin = '';
const CH = 0x8000;
for (let i = 0; i < buf.length; i += CH) {
  bin += String.fromCharCode.apply(null, buf.subarray(i, i + CH));
}

return {
  liveComps,
  stepSize: stepFile.size,
  stepBase64: btoa(bin)
};
"""


def extract_mecad_ir(
    project_path: str | Path,
    out_ir_path: str | Path,
    step_out_path: str | Path | None = None,
    max_external_height_mm: float | None = None,
    boss_od_mm: float = 6.0,
    topology: str = "standard",
    tilt_deg: float = 0.0,
    fastening: str = "screw_boss",
    cantilever_buttons: bool = True,
    thermal_vents: bool = True,
    forbid_cutout: bool = False,
    forbid_part_swap: bool = False,
    cli_executable: str | None = None,
) -> MecadIR:
    """Parse `.eprj3`/`.epcb2`, export `PCB.step` via native `lceda-pro` CLI,
    and calibrate the exact 2D(mil) <-> 3D STEP(mm) coordinate transform.
    """
    drv = LCEDADriver(cli_executable)
    eprj3_file = drv.find_eprj3(project_path)
    proj_dir = eprj3_file.parent
    epcb2_files = sorted((proj_dir / "pcb").glob("*.epcb2"))
    if not epcb2_files:
        raise FileNotFoundError(f"No .epcb2 file found under {(proj_dir / 'pcb').as_posix()}")
    epcb2_path = epcb2_files[0]

    docs = _parse_container_records(epcb2_path)
    footprint_db: dict[str, dict[str, Any]] = {}
    pcb_doc: list[tuple[dict[str, Any], dict[str, Any]]] = []

    for doc in docs:
        doc_head_body = doc[0][1]
        dtype = doc_head_body.get("docType")
        duuid = doc_head_body.get("uuid", "")
        if dtype == "FOOTPRINT":
            title = ""
            pads: list[dict[str, Any]] = []
            body_boxes: list[tuple[float, float, float, float]] = []
            for h, b in doc[1:]:
                rtype = h.get("type")
                if rtype == "META":
                    title = str(b.get("title", ""))
                elif rtype == "PAD":
                    dp = b.get("defaultPad") or {}
                    hole = b.get("hole") or {}
                    drill_mil = float(hole.get("width") or 0.0) if isinstance(hole, dict) else 0.0
                    pads.append(
                        {
                            "num": str(b.get("num", "")),
                            "cx": float(b.get("centerX", 0.0)),
                            "cy": float(b.get("centerY", 0.0)),
                            "w": float(dp.get("width", 0.0)),
                            "h": float(dp.get("height", 0.0)),
                            "drill_mil": drill_mil,
                            "layer": int(b.get("layerId", 1)),
                        }
                    )
                elif rtype == "POLY" and int(b.get("layerId", 0)) in (48, 3):
                    bx1, by1, bx2, by2, _, _ = _parse_polyline_bbox_mil(b.get("path") or [])
                    if bx2 > bx1 and by2 > by1:
                        body_boxes.append((bx1, by1, bx2, by2))
            if body_boxes:
                min_x = min(x[0] for x in body_boxes)
                min_y = min(x[1] for x in body_boxes)
                max_x = max(x[2] for x in body_boxes)
                max_y = max(x[3] for x in body_boxes)
            elif pads:
                min_x = min(p["cx"] - p["w"] / 2.0 for p in pads)
                min_y = min(p["cy"] - p["h"] / 2.0 for p in pads)
                max_x = max(p["cx"] + p["w"] / 2.0 for p in pads)
                max_y = max(p["cy"] + p["h"] / 2.0 for p in pads)
            else:
                min_x = min_y = -20.0
                max_x = max_y = 20.0
            footprint_db[duuid] = {
                "title": title,
                "pads": pads,
                "bbox_mil": (min_x, min_y, max_x, max_y),
            }
        elif dtype == "PCB":
            pcb_doc = doc

    if not pcb_doc:
        raise RuntimeError(f"No main PCB document found inside {epcb2_path.as_posix()}")

    # Extract board outline, copper layer count, and placed component metadata from PCB main doc
    copper_layers = 0
    outline_bbox_mil = (0.0, 0.0, 2000.0, 1400.0)
    corner_r_mil = 0.0
    outline_verts_mil: list[list[float]] = []
    comp_records: dict[str, dict[str, Any]] = {}
    comp_attrs: dict[str, dict[str, str]] = {}

    for h, b in pcb_doc[1:]:
        rtype = h.get("type")
        rid = str(h.get("id", ""))
        if rtype == "LAYER":
            if b.get("use") and str(b.get("layerType", "")).upper() in ("TOP", "BOTTOM", "INNER", "SIGNAL", "PLANE"):
                copper_layers += 1
        elif rtype == "POLY" and (int(b.get("layerId", 0)) == 11 or b.get("polyType") == "BOARD_OUTLINE"):
            bx1, by1, bx2, by2, cr, verts = _parse_polyline_bbox_mil(b.get("path") or [])
            if bx2 > bx1 and by2 > by1:
                outline_bbox_mil = (bx1, by1, bx2, by2)
                corner_r_mil = cr
                outline_verts_mil = verts
        elif rtype == "COMPONENT":
            comp_records[rid] = b
            comp_attrs.setdefault(rid, {})
        elif rtype == "ATTR":
            pid = str(b.get("parentId", ""))
            key = str(b.get("key", ""))
            val = "" if b.get("value") is None else str(b.get("value"))
            if pid and key:
                comp_attrs.setdefault(pid, {})[key] = val

    # Prepare default Height map for components lacking explicit Height
    preliminary_heights: dict[str, str] = {}
    parsed_items: list[dict[str, Any]] = []
    for cid, cbody in comp_records.items():
        attrs = comp_attrs.get(cid, {})
        des = attrs.get("Designator", "")
        fp_uuid = attrs.get("Footprint", "")
        fp_info = footprint_db.get(fp_uuid, {})
        pkg_name = fp_info.get("title") or attrs.get("FootprintName") or ""
        dev_name = ""
        try:
            dev_obj = json.loads(cbody.get("attrs", {}).get("DeviceName", "{}"))
            dev_name = str(dev_obj.get("name", ""))
        except Exception:
            dev_name = ""
        if not pkg_name:
            pkg_name = dev_name
        val_str = attrs.get("Value") or attrs.get("Name") or dev_name or ""
        pads = fp_info.get("pads", [])
        max_drill_mm = max((mil_to_mm(p["drill_mil"]) for p in pads), default=0.0)
        cat = _classify_component(des, pkg_name, val_str, max_drill_mm, len(pads))
        nom_h = NOMINAL_HEIGHTS_MM.get(cat, 1.50)
        explicit_h = attrs.get("Height") or attrs.get("3D Model Height")
        h_mm = _parse_height_mm(explicit_h, nom_h)
        if not explicit_h:
            preliminary_heights[des] = f"{h_mm:.2f}mm"
        power_mw = _estimate_power_mw(cat, pkg_name, val_str, attrs.get("Power_mW"))
        parsed_items.append(
            {
                "cid": cid,
                "designator": des,
                "package": pkg_name,
                "value": val_str,
                "category": cat,
                "pads": pads,
                "max_drill_mm": max_drill_mm,
                "fp_bbox_mil": fp_info.get("bbox_mil", (-20.0, -20.0, 20.0, 20.0)),
                "x_mil": float(cbody.get("x", 0.0)),
                "y_mil": float(cbody.get("y", 0.0)),
                "angle_deg": float(cbody.get("angle", 0.0)),
                "layer_id": int(cbody.get("layerId", 1)),
                "locked": bool(cbody.get("locked", False)),
                "height_mm": h_mm,
                "power_mw": power_mw,
            }
        )

    out_ir_file = Path(out_ir_path).resolve()
    out_ir_file.parent.mkdir(parents=True, exist_ok=True)
    final_step_path = (
        Path(step_out_path).resolve()
        if step_out_path
        else (out_ir_file.parent / "PCB.step").resolve()
    )
    final_step_path.parent.mkdir(parents=True, exist_ok=True)

    # Open official headless session to sync live component positions & export true 3D STEP
    with drv.open_session(eprj3_file, headless=True) as sess:
        live_res = sess.invoke(
            JS_SYNC_AND_EXPORT_STEP,
            args={"defaultHeights": preliminary_heights},
            timeout_ms=180000,
        )

    final_step_path.write_bytes(base64.b64decode(live_res["stepBase64"]))
    live_by_des = {c["designator"]: c for c in live_res.get("liveComps", []) if c.get("designator")}

    for item in parsed_items:
        live = live_by_des.get(item["designator"])
        if live:
            item["cid"] = live["id"]
            item["x_mil"] = float(live["x"])
            item["y_mil"] = float(live["y"])
            item["angle_deg"] = float(live["rotation"])
            item["layer_id"] = int(live["layer"])
            item["locked"] = bool(live["locked"])
            op = live.get("otherProperty") or {}
            if op.get("Height"):
                item["height_mm"] = _parse_height_mm(op["Height"], item["height_mm"])

    # Board outline in 2D mm
    b_min_x = mil_to_mm(outline_bbox_mil[0])
    b_min_y = mil_to_mm(outline_bbox_mil[1])
    b_max_x = mil_to_mm(outline_bbox_mil[2])
    b_max_y = mil_to_mm(outline_bbox_mil[3])
    b_w = round(b_max_x - b_min_x, 4)
    b_h = round(b_max_y - b_min_y, 4)
    verts_mm = [[mil_to_mm(v[0]), mil_to_mm(v[1])] for v in outline_verts_mil]

    # Import exported PCB.step into OpenCASCADE (`build123d`) for exact 2D<->3D calibration
    step_compound = import_step(str(final_step_path))
    solids = list(step_compound.solids())
    if not solids:
        raise RuntimeError(f"Exported STEP {final_step_path.as_posix()} contains 0 solids")

    # Identify PCB substrate solid (largest XY footprint matching board dimensions)
    def _board_score(s: Any) -> float:
        bb = s.bounding_box()
        sx, sy, sz = bb.size.X, bb.size.Y, bb.size.Z
        return abs(sx - b_w) + abs(sy - b_h) + abs(sz - 1.6) * 2.0

    board_solid = min(solids, key=_board_score)
    board_bb = board_solid.bounding_box()
    comp_solids = [s for s in solids if s is not board_solid]

    pcb_cx_2d = 0.5 * (b_min_x + b_max_x)
    pcb_cy_2d = 0.5 * (b_min_y + b_max_y)
    step_cx_3d = 0.5 * (board_bb.min.X + board_bb.max.X)
    step_cy_3d = 0.5 * (board_bb.min.Y + board_bb.max.Y)
    board_thickness_mm = round(board_bb.size.Z, 4)

    offset_x = round(step_cx_3d - pcb_cx_2d, 5)
    offset_y = round(step_cy_3d - pcb_cy_2d, 5)

    # Match each non-hole component against 3D STEP component solids to compute true RMS calibration error
    # and bind exact 3D B-rep bounding boxes!
    sq_errors: list[float] = []
    used_solid_indices: set[int] = set()

    mounting_holes: list[MountingHoleSpec] = []
    components: list[ComponentSpec] = []

    transform = Transform2DTo3D(
        scale_x=1.0,
        scale_y=1.0,
        offset_x_mm=offset_x,
        offset_y_mm=offset_y,
        pcb_bottom_z_mm=round(board_bb.min.Z, 4),
        pcb_top_z_mm=round(board_bb.max.Z, 4),
        rms_error_mm=0.0,
        method="step_substrate_and_component_matching",
    )

    for item in sorted(parsed_items, key=lambda d: d["designator"]):
        x_mm = mil_to_mm(item["x_mil"])
        y_mm = mil_to_mm(item["y_mil"])
        sx_mm, sy_mm = transform.pcb_to_step_xy(x_mm, y_mm)

        if item["category"] == "mounting_hole":
            pads = item["pads"]
            pad_dia_mm = max((mil_to_mm(max(p["w"], p["h"])) for p in pads), default=item["max_drill_mm"] + 1.5)
            edge_gap = min(
                abs(sx_mm - board_bb.min.X),
                abs(board_bb.max.X - sx_mm),
                abs(sy_mm - board_bb.min.Y),
                abs(board_bb.max.Y - sy_mm),
            )
            mounting_holes.append(
                MountingHoleSpec(
                    id=item["designator"],
                    x_mm=x_mm,
                    y_mm=y_mm,
                    step_x_mm=sx_mm,
                    step_y_mm=sy_mm,
                    drill_dia_mm=round(item["max_drill_mm"], 3),
                    pad_dia_mm=round(pad_dia_mm, 3),
                    screw_standard=_screw_standard_from_drill(item["max_drill_mm"]),
                    edge_min_gap_mm=round(edge_gap, 3),
                )
            )
            continue

        span_x_mil, span_y_mil = _rotate_bbox_mil(*item["fp_bbox_mil"], item["angle_deg"])
        body_w_mm = round(mil_to_mm(span_x_mil), 3)
        body_l_mm = round(mil_to_mm(span_y_mil), 3)
        layer_name = "bottom" if item["layer_id"] == 2 else "top"

        # Match nearest unused STEP component solid within 2.5 mm XY
        best_idx: int | None = None
        best_dist = 999.0
        for idx, cs in enumerate(comp_solids):
            if idx in used_solid_indices:
                continue
            cbb = cs.bounding_box()
            ccx = 0.5 * (cbb.min.X + cbb.max.X)
            ccy = 0.5 * (cbb.min.Y + cbb.max.Y)
            dist = math.hypot(ccx - sx_mm, ccy - sy_mm)
            if dist < best_dist and dist < 2.5:
                best_dist = dist
                best_idx = idx

        if best_idx is not None:
            used_solid_indices.add(best_idx)
            cbb = comp_solids[best_idx].bounding_box()
            sq_errors.append(best_dist * best_dist)
            bbox_min = [round(cbb.min.X, 4), round(cbb.min.Y, 4), round(cbb.min.Z, 4)]
            bbox_max = [round(cbb.max.X, 4), round(cbb.max.Y, 4), round(cbb.max.Z, 4)]
            body_w_mm = round(cbb.size.X, 4)
            body_l_mm = round(cbb.size.Y, 4)
            measured_h = (
                cbb.max.Z - transform.pcb_top_z_mm
                if layer_name == "top"
                else transform.pcb_bottom_z_mm - cbb.min.Z
            )
            height_mm = round(max(measured_h, item["height_mm"]), 4)
        else:
            h_val = item["height_mm"]
            if layer_name == "top":
                z0, z1 = transform.pcb_top_z_mm, transform.pcb_top_z_mm + h_val
            else:
                z0, z1 = transform.pcb_bottom_z_mm - h_val, transform.pcb_bottom_z_mm
            bbox_min = [round(sx_mm - body_w_mm / 2.0, 4), round(sy_mm - body_l_mm / 2.0, 4), round(z0, 4)]
            bbox_max = [round(sx_mm + body_w_mm / 2.0, 4), round(sy_mm + body_l_mm / 2.0, 4), round(z1, 4)]
            height_mm = round(h_val, 4)

        # Detect board-edge facing direction & inset distance for edge connectors (e.g. USB-C)
        edge_facing: str | None = None
        edge_inset_mm: float | None = None
        if item["category"] in ("usb_c", "connector"):
            gaps = {
                "left": max(0.0, bbox_min[0] - board_bb.min.X),
                "right": max(0.0, board_bb.max.X - bbox_max[0]),
                "front": max(0.0, bbox_min[1] - board_bb.min.Y),
                "rear": max(0.0, board_bb.max.Y - bbox_max[1]),
            }
            nearest_edge, min_gap = min(gaps.items(), key=lambda kv: kv[1])
            if item["category"] == "usb_c" or min_gap <= 3.0:
                edge_facing = nearest_edge
                edge_inset_mm = round(min_gap, 4)

        low_prof = LOW_PROFILE_ALTERNATIVES_MM.get(item["category"])
        if low_prof is not None and low_prof >= height_mm:
            low_prof = None

        components.append(
            ComponentSpec(
                designator=item["designator"],
                primitive_id=item["cid"],
                package=item["package"],
                value=item["value"],
                category=item["category"],
                layer=layer_name,
                x_mm=x_mm,
                y_mm=y_mm,
                step_x_mm=sx_mm,
                step_y_mm=sy_mm,
                rotation_deg=item["angle_deg"],
                body_width_mm=body_w_mm,
                body_length_mm=body_l_mm,
                height_mm=height_mm,
                bbox_min_mm=bbox_min,
                bbox_max_mm=bbox_max,
                edge_facing=edge_facing,
                edge_inset_mm=edge_inset_mm,
                power_mw=item["power_mw"],
                replaceable_low_profile_h_mm=low_prof,
                locked=item["locked"],
            )
        )

    if sq_errors:
        transform.rms_error_mm = round(math.sqrt(sum(sq_errors) / len(sq_errors)), 5)

    corner_r_mm = mil_to_mm(corner_r_mil)
    if len(verts_mm) > 5 and corner_r_mm == 0.0:
        shape_kind = "polygon"
    elif corner_r_mm > 0.05:
        shape_kind = "rounded_rect"
    else:
        shape_kind = "rect"

    enc_params = EnclosureParams(
        topology=topology,
        tilt_deg=tilt_deg if topology == "desktop_tilt" and tilt_deg > 0 else (25.0 if topology == "desktop_tilt" else 0.0),
        fastening=fastening,
        cantilever_buttons=cantilever_buttons,
        thermal_vents=thermal_vents,
        forbid_cutout=forbid_cutout,
        forbid_part_swap=forbid_part_swap,
        boss_od_mm=boss_od_mm,
        top_clamp_collar_od_mm=boss_od_mm,
        outer_fillet_r_mm=max(2.5, corner_r_mm + 2.0) if corner_r_mm > 0 else 2.5,
        max_external_height_mm=max_external_height_mm,
    )

    ir = MecadIR(
        project_name=eprj3_file.stem,
        project_dir=proj_dir.as_posix(),
        eprj3_path=eprj3_file.as_posix(),
        step_path=final_step_path.as_posix(),
        client_version=drv.version,
        board=BoardOutlineSpec(
            min_x_mm=round(board_bb.min.X, 4),
            min_y_mm=round(board_bb.min.Y, 4),
            max_x_mm=round(board_bb.max.X, 4),
            max_y_mm=round(board_bb.max.Y, 4),
            width_mm=round(board_bb.size.X, 4),
            height_mm=round(board_bb.size.Y, 4),
            thickness_mm=board_thickness_mm,
            corner_radius_mm=round(corner_r_mm, 4),
            layers=max(copper_layers, 2),
            shape_kind=shape_kind,
            vertices_mm=verts_mm,
        ),
        transform=transform,
        mounting_holes=mounting_holes,
        components=components,
        enclosure_params=enc_params,
    )
    ir.save(out_ir_file)
    return ir


JS_SURGICAL_ECO = r"""
async function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
try { await eda.dmt_Project.waitForReady(); } catch (e) {}

let pcbs = [];
for (let i = 0; i < 30 && (!Array.isArray(pcbs) || !pcbs.length); i++) {
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
  if (!pcbs || !pcbs.length) await sleep(500);
}
const pcbTab = await eda.dmt_EditorControl.openDocument(pcbs[0].uuid);
await sleep(1000);

const moves = __CLI__.args.moves || [];
const ecoLogs = [];

function keyPt(x, y) {
  return `${Math.round(x * 20) / 20},${Math.round(y * 20) / 20}`;
}

function nearPt(x1, y1, x2, y2, tol) {
  return Math.hypot(x1 - x2, y1 - y2) <= tol;
}

for (const mv of moves) {
  const comps = await eda.pcb_PrimitiveComponent.getAll();
  const target = comps.find((c) => c.getState_Designator() === mv.designator);
  if (!target) {
    throw new Error(`Designator ${mv.designator} not found on PCB`);
  }
  const compId = target.getState_PrimitiveId();
  const oldX = target.getState_X();
  const oldY = target.getState_Y();
  const newX = Math.round((oldX + mv.dx_mil) * 100) / 100;
  const newY = Math.round((oldY + mv.dy_mil) * 100) / 100;

  const compPadsBefore = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(compId);
  const allPadsBefore = await eda.pcb_PrimitivePad.getAll();
  const allVias = await eda.pcb_PrimitiveVia.getAll();
  const allLines = await eda.pcb_PrimitiveLine.getAll();

  const myPadIds = new Set(compPadsBefore.map((p) => p.getState_PrimitiveId()));
  const otherAnchors = [];
  for (const p of allPadsBefore) {
    if (!myPadIds.has(p.getState_PrimitiveId())) {
      otherAnchors.push({ x: p.getState_X(), y: p.getState_Y(), net: p.getState_Net() });
    }
  }
  for (const v of allVias) {
    otherAnchors.push({ x: v.getState_X(), y: v.getState_Y(), net: v.getState_Net() });
  }

  // Build per-layer, per-net segment graph so we rip up ONLY the dead-end trace chain
  // feeding each pad of the moving component back to its nearest tee/pad/via anchor!
  const lineRecs = allLines.map((ln) => ({
    id: ln.getState_PrimitiveId(),
    net: ln.getState_Net(),
    layer: ln.getState_Layer(),
    x1: ln.getState_StartX(),
    y1: ln.getState_StartY(),
    x2: ln.getState_EndX(),
    y2: ln.getState_EndY(),
    width: ln.getState_LineWidth() || 12
  }));

  const toDeleteIds = new Set();
  const reconnectTasks = [];

  for (const pad of compPadsBefore) {
    const px = pad.getState_X();
    const py = pad.getState_Y();
    const pNet = pad.getState_Net();
    const padNum = pad.getState_PadNumber();
    if (!pNet || pNet === 'NC') continue;

    const sameNetLines = lineRecs.filter((r) => r.net === pNet);
    // Degree count at vertices
    const degMap = new Map();
    for (const r of sameNetLines) {
      const k1 = `${r.layer}:${keyPt(r.x1, r.y1)}`;
      const k2 = `${r.layer}:${keyPt(r.x2, r.y2)}`;
      degMap.set(k1, (degMap.get(k1) || 0) + 1);
      degMap.set(k2, (degMap.get(k2) || 0) + 1);
    }

    // Find segments starting/ending on this pad
    const startHits = sameNetLines.filter(
      (r) => !toDeleteIds.has(r.id) && (nearPt(r.x1, r.y1, px, py, 3.0) || nearPt(r.x2, r.y2, px, py, 3.0))
    );

    for (const firstSeg of startHits) {
      toDeleteIds.add(firstSeg.id);
      let curX = nearPt(firstSeg.x1, firstSeg.y1, px, py, 3.0) ? firstSeg.x2 : firstSeg.x1;
      let curY = nearPt(firstSeg.x1, firstSeg.y1, px, py, 3.0) ? firstSeg.y2 : firstSeg.y1;
      const layer = firstSeg.layer;
      const width = firstSeg.width;

      // Walk back degree-2 chain until hitting another pad/via or a >=3-way tee junction
      for (let step = 0; step < 8; step++) {
        const hitsAnchor = otherAnchors.some((a) => a.net === pNet && nearPt(a.x, a.y, curX, curY, 3.0));
        const deg = degMap.get(`${layer}:${keyPt(curX, curY)}`) || 0;
        if (hitsAnchor || deg !== 2) break;
        const nextSeg = sameNetLines.find(
          (r) =>
            !toDeleteIds.has(r.id) &&
            r.layer === layer &&
            (nearPt(r.x1, r.y1, curX, curY, 2.0) || nearPt(r.x2, r.y2, curX, curY, 2.0))
        );
        if (!nextSeg) break;
        toDeleteIds.add(nextSeg.id);
        const nx = nearPt(nextSeg.x1, nextSeg.y1, curX, curY, 2.0) ? nextSeg.x2 : nextSeg.x1;
        const ny = nearPt(nextSeg.x1, nextSeg.y1, curX, curY, 2.0) ? nextSeg.y2 : nextSeg.y1;
        curX = nx;
        curY = ny;
      }

      reconnectTasks.push({
        padNum,
        net: pNet,
        layer,
        width,
        anchorX: curX,
        anchorY: curY
      });
    }
  }

  if (toDeleteIds.size > 0) {
    await eda.pcb_PrimitiveLine.delete(Array.from(toDeleteIds));
  }

  // Move only the target colliding component
  await eda.pcb_PrimitiveComponent.modify(compId, { x: newX, y: newY });
  await sleep(300);

  // Fetch updated pad coordinates, remaining foreign copper tracks, and pad radii for obstacle-aware routing
  const compPadsAfter = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(compId);
  const allPadsAfter = await eda.pcb_PrimitivePad.getAll();
  const allViasAfter = await eda.pcb_PrimitiveVia.getAll();
  const remainingLinesAfter = await eda.pcb_PrimitiveLine.getAll();

  const padObstacles = allPadsAfter
    .filter((p) => p.getState_Net() !== '')
    .map((p) => ({
      id: p.getState_PrimitiveId(),
      x: p.getState_X(),
      y: p.getState_Y(),
      net: p.getState_Net(),
      layer: p.getState_Layer(),
      radius: 0.5 * Math.max(p.getState_Width ? p.getState_Width() : 36, p.getState_Height ? p.getState_Height() : 36, 34)
    }));
  for (const v of allViasAfter) {
    padObstacles.push({
      id: v.getState_PrimitiveId(),
      x: v.getState_X(),
      y: v.getState_Y(),
      net: v.getState_Net(),
      layer: 12,
      radius: 0.5 * (v.getState_Diameter ? v.getState_Diameter() : 26)
    });
  }

  const segObstacles = remainingLinesAfter.map((ln) => ({
    net: ln.getState_Net(),
    layer: ln.getState_Layer(),
    x1: ln.getState_StartX(),
    y1: ln.getState_StartY(),
    x2: ln.getState_EndX(),
    y2: ln.getState_EndY(),
    halfW: 0.5 * (ln.getState_LineWidth() || 10)
  }));

  function segDistToPt(ax, ay, bx, by, px, py) {
    const vx = bx - ax, vy = by - ay;
    const len2 = vx * vx + vy * vy;
    if (len2 < 1e-6) return Math.hypot(px - ax, py - ay);
    let t = ((px - ax) * vx + (py - ay) * vy) / len2;
    t = Math.max(0, Math.min(1, t));
    return Math.hypot(px - (ax + t * vx), py - (ay + t * vy));
  }

  function orient2d(ax, ay, bx, by, cx, cy) {
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
  }

  function segsProperlyIntersect(ax, ay, bx, by, cx, cy, dx, dy) {
    const o1 = orient2d(ax, ay, bx, by, cx, cy);
    const o2 = orient2d(ax, ay, bx, by, dx, dy);
    const o3 = orient2d(cx, cy, dx, dy, ax, ay);
    const o4 = orient2d(cx, cy, dx, dy, bx, by);
    if (((o1 > 0 && o2 < 0) || (o1 < 0 && o2 > 0)) && ((o3 > 0 && o4 < 0) || (o3 < 0 && o4 > 0))) {
      return true;
    }
    return false;
  }

  function segToSegDist(ax, ay, bx, by, cx, cy, dx, dy) {
    if (segsProperlyIntersect(ax, ay, bx, by, cx, cy, dx, dy)) return 0;
    return Math.min(
      segDistToPt(ax, ay, bx, by, cx, cy),
      segDistToPt(ax, ay, bx, by, dx, dy),
      segDistToPt(cx, cy, dx, dy, ax, ay),
      segDistToPt(cx, cy, dx, dy, bx, by)
    );
  }

  function routeEdgeClearance(pts, net, layer, width) {
    const halfW = 0.5 * width;
    let minEdgeGap = 99999;
    for (let i = 0; i < pts.length - 1; i++) {
      const [ax, ay] = pts[i];
      const [bx, by] = pts[i + 1];
      if (Math.hypot(bx - ax, by - ay) < 0.5) continue;
      for (const ob of padObstacles) {
        if (ob.net === net) continue;
        if (ob.layer !== 12 && ob.layer !== layer) continue;
        const gap = segDistToPt(ax, ay, bx, by, ob.x, ob.y) - ob.radius - halfW;
        if (gap < minEdgeGap) minEdgeGap = gap;
      }
      for (const sb of segObstacles) {
        if (sb.net === net || sb.layer !== layer) continue;
        const gap = segToSegDist(ax, ay, bx, by, sb.x1, sb.y1, sb.x2, sb.y2) - sb.halfW - halfW;
        if (gap < minEdgeGap) minEdgeGap = gap;
      }
    }
    return minEdgeGap;
  }

  let createdSegments = 0;
  for (const task of reconnectTasks) {
    const padObj = compPadsAfter.find((p) => p.getState_PadNumber() === task.padNum);
    if (!padObj) continue;
    const tx = padObj.getState_X();
    const ty = padObj.getState_Y();
    const ax = task.anchorX;
    const ay = task.anchorY;

    const candidates = [];
    if (Math.abs(ax - tx) < 0.5 || Math.abs(ay - ty) < 0.5) {
      candidates.push([[ax, ay], [tx, ty]]);
    } else {
      // Primary L-routes (VH first, then HV)
      candidates.push([[ax, ay], [ax, ty], [tx, ty]]);
      candidates.push([[ax, ay], [tx, ay], [tx, ty]]);
    }
    // Dogleg U/Z-detour candidates around blocking pads/tracks
    const minY = Math.min(ay, ty), maxY = Math.max(ay, ty);
    const minX = Math.min(ax, tx), maxX = Math.max(ax, tx);
    for (const off of [65, 95, 130]) {
      if (minY - off > 40) candidates.push([[ax, ay], [ax, minY - off], [tx, minY - off], [tx, ty]]);
      candidates.push([[ax, ay], [ax, maxY + off], [tx, maxY + off], [tx, ty]]);
      if (minX - off > 40) candidates.push([[ax, ay], [minX - off, ay], [minX - off, ty], [tx, ty]]);
      candidates.push([[ax, ay], [maxX + off, ay], [maxX + off, ty], [tx, ty]]);
    }

    let chosenPts = candidates[0];
    let bestScore = -999999;
    for (const cand of candidates) {
      const edgeGap = routeEdgeClearance(cand, task.net, task.layer, task.width);
      let pathLen = 0;
      for (let k = 0; k < cand.length - 1; k++) {
        pathLen += Math.hypot(cand[k + 1][0] - cand[k][0], cand[k + 1][1] - cand[k][1]);
      }
      // Strongly require >= 10 mil edge-to-edge clearance, then prefer shorter clean paths
      const feasibleBonus = edgeGap >= 10.0 ? 100000 : edgeGap * 1000;
      const score = feasibleBonus + Math.min(edgeGap, 40) * 5 - pathLen * 0.2;
      if (score > bestScore) {
        bestScore = score;
        chosenPts = cand;
      }
    }

    for (let i = 0; i < chosenPts.length - 1; i++) {
      const [sx, sy] = chosenPts[i];
      const [ex, ey] = chosenPts[i + 1];
      if (Math.hypot(ex - sx, ey - sy) < 0.5) continue;
      await eda.pcb_PrimitiveLine.create(task.net, task.layer, sx, sy, ex, ey, task.width, false);
      segObstacles.push({
        net: task.net,
        layer: task.layer,
        x1: sx,
        y1: sy,
        x2: ex,
        y2: ey,
        halfW: 0.5 * task.width
      });
      createdSegments += 1;
    }
  }

  ecoLogs.push({
    designator: mv.designator,
    old_pos_mil: [oldX, oldY],
    new_pos_mil: [newX, newY],
    ripped_segments: toDeleteIds.size,
    routed_segments: createdSegments
  });
}

// Rebuild copper pours and save PCB
try { await eda.pcb_PrimitivePour.rebuildAllCopperRegions(); } catch (e) {}
await sleep(800);
await eda.pcb_Document.save();
await sleep(1000);

// Native client DRC verification
const rawDrcDetails = await eda.pcb_Drc.check(true, false, true);
const physicalViolations = (Array.isArray(rawDrcDetails) ? rawDrcDetails : []).filter(
  (cat) => cat && cat.name !== 'Netlist Error'
);

// Capture updated PCB screenshot
try { await eda.pcb_Document.zoomToBoardOutline(); } catch (e) {}
await sleep(700);
const pcbImg = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(pcbTab);
let pcbPngB64 = null;
if (pcbImg) {
  const buf = new Uint8Array(await pcbImg.arrayBuffer());
  let bin = '';
  for (let i = 0; i < buf.length; i += 0x8000) {
    bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
  }
  pcbPngB64 = btoa(bin);
}

return {
  ecoLogs,
  physicalDrcCategoryCount: physicalViolations.length,
  physicalViolations,
  rawDrcDetails,
  pcbPngB64
};
"""


def apply_eco_moves(
    project_path: str | Path,
    moves: list[ECOMoveSpec],
    out_dir: str | Path,
    cli_executable: str | None = None,
) -> dict[str, Any]:
    """Execute surgical component push + local trace rip-up/reroute inside JLCEDA Pro."""
    drv = LCEDADriver(cli_executable)
    eprj3_file = drv.find_eprj3(project_path)
    out_path = Path(out_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)

    js_moves = [
        {
            "designator": m.designator,
            "dx_mil": mm_to_mil(m.dx_mm),
            "dy_mil": mm_to_mil(m.dy_mm),
            "reason": m.reason,
        }
        for m in moves
    ]

    with drv.open_session(eprj3_file, headless=True) as sess:
        res = sess.invoke(JS_SURGICAL_ECO, args={"moves": js_moves}, timeout_ms=180000)

    png_path: str | None = None
    if res.get("pcbPngB64"):
        p = out_path / "pcb_after_eco.png"
        p.write_bytes(base64.b64decode(res["pcbPngB64"]))
        png_path = p.as_posix()
        res.pop("pcbPngB64", None)

    res["pcb_screenshot_path"] = png_path
    res["physical_drc_clean"] = res.get("physicalDrcCategoryCount", 99) == 0
    return res
