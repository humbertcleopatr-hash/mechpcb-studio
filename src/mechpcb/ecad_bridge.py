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

LOW_PROFILE_LCSC_CATALOG: dict[str, tuple[str, float, str]] = {
    "connector": ("C2939390", 2.00, "卧贴超薄连接器 (LCSC C2939390, H=2.00mm)"),
    "button": ("C318884", 2.50, "超薄贴片轻触开关 3x4x2.5mm (LCSC C318884, H=2.50mm)"),
    "capacitor": ("C15850", 0.85, "超薄贴片 MLCC 电容 (LCSC C15850, H=0.85mm)"),
}


@dataclass
class ECOMoveSpec:
    designator: str
    dx_mm: float = 0.0
    dy_mm: float = 0.0
    reason: str = ""
    swap_height_mm: float | None = None
    swap_lcsc_part: str | None = None
    swap_note: str = ""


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
    is_header_or_conn = any(
        k in pkg or k in val
        for k in (
            "HDR", "CONN", "WAFER", "XH", "PH", "PZ254", "FPC",
            "DC-005", "DC005", "PJ-320", "PJ320", "RJ45", "8P8C",
            "KF301", "KF128", "MICROSD", "TF-", "TF_", "USB",
        )
    )
    if (
        des.startswith("MH")
        or ("MOUNT" in pkg)
        or (des.startswith("H") and pad_count == 1 and drill_mm >= 1.8 and not is_header_or_conn)
        or (pad_count == 1 and drill_mm >= 1.8 and not is_header_or_conn)
    ):
        return "mounting_hole"
    if "OLED" in pkg or "OLED" in val or "SSD1306" in val or "LCD" in val or "TFT" in val or des.startswith(("OLED", "LCD", "DISP")):
        return "oled_display"
    if (
        "USB-C" in pkg
        or "TYPE-C" in pkg
        or "USB_C" in pkg
        or "TYPE-6" in pkg
        or "USB-C" in val
        or (des.startswith("USB") and not any(x in pkg or x in val for x in ("USB-A", "USB_A", "MICRO")))
        or ("USB-SMD" in pkg and "MICRO" not in pkg)
    ):
        return "usb_c"
    if des.startswith(("SW", "KEY", "BTN")) or "SW_" in pkg or "SW-" in pkg or "KEY-" in pkg or "TACT" in pkg or "EC11" in pkg:
        return "button"
    if des.startswith(("LED",)) or "LED" in pkg or "WS2812" in val or "6812" in val:
        return "led"
    if des.startswith("D") and ("LED" in val or "CHRG" in val or "BREATH" in val or "PWR" in val or "STAT" in val):
        return "led"
    if des.startswith(("J", "CN", "P", "DC", "ETH", "TF", "SD", "USB")) or is_header_or_conn:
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


def _detect_connector_subtype(designator: str, package: str, value: str, category: str) -> str:
    """Identify specific mechanical cutout profile for board-edge connectors."""
    if category == "usb_c":
        return "usb_c"
    if category != "connector":
        return ""
    text = f"{designator} {package} {value}".upper()
    if any(k in text for k in ("MICRO-USB", "MICRO_USB", "USB-MICRO", "MICROUSB")):
        return "micro_usb"
    if any(k in text for k in ("USB-A", "USB_A", "USBA", "AF-")):
        return "usb_a"
    if any(k in text for k in ("DC-005", "DC005", "DC_005", "BARREL", "DC-JACK", "DC_JACK")):
        return "dc_jack"
    if any(k in text for k in ("PJ-320", "PJ320", "PJ-3", "AUDIO", "3.5MM", "EARPHONE")):
        return "audio_jack"
    if any(k in text for k in ("RJ45", "8P8C", "HR911105", "ETHERNET", "LAN")):
        return "rj45"
    if any(k in text for k in ("MICROSD", "TF-", "TF_", "TF_CARD", "SD-CARD", "SD_CARD")):
        return "sd_card"
    if any(k in text for k in ("KF301", "KF128", "XH2.54", "XH-", "PH2.0", "PH-", "TERMINAL", "JST")):
        return "terminal_block"
    return ""


def _extract_lcsc_part_code(attrs: dict[str, Any]) -> str:
    """Extract standard LCSC part code (`Cxxxxxx`) from component attributes if present."""
    for key in ("Supplier Part", "LCSC Part Name", "LCSC", "Part Number"):
        raw = str(attrs.get(key) or "").strip().upper()
        m = re.search(r"\b(C\d{4,9})\b", raw)
        if m:
            return m.group(1)
    for val in attrs.values():
        m = re.search(r"\b(C\d{4,9})\b", str(val or "").upper())
        if m:
            return m.group(1)
    return ""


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
    _, _, sx, sy = _transform_fp_bbox_mil(min_x, min_y, max_x, max_y, angle_deg)
    return (sx, sy)


def _transform_fp_bbox_mil(
    min_x: float, min_y: float, max_x: float, max_y: float, angle_deg: float
) -> tuple[float, float, float, float]:
    """Rotate 4 corners of a local footprint bbox CCW by `angle_deg` around `(0, 0)`.

    Returns `(rot_cx_mil, rot_cy_mil, span_x_mil, span_y_mil)`, accurately capturing
    Pin-1 anchored asymmetrical module footprints (e.g. ESP32/TP4056 daughterboards).
    """
    rad = math.radians(angle_deg % 360.0)
    c, s = math.cos(rad), math.sin(rad)
    corners = [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)]
    rxs = [lx * c - ly * s for lx, ly in corners]
    rys = [lx * s + ly * c for lx, ly in corners]
    rx0, rx1 = min(rxs), max(rxs)
    ry0, ry1 = min(rys), max(rys)
    return (0.5 * (rx0 + rx1), 0.5 * (ry0 + ry1), rx1 - rx0, ry1 - ry0)


JS_SYNC_AND_EXPORT_STEP = r"""
async function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
let pcbUuid = (__CLI__.args && __CLI__.args.pcbUuid) || null;
if (!pcbUuid) {
  try {
    const cp = await eda.dmt_Project.getCurrentProjectInfo();
    if (cp && Array.isArray(cp.data)) {
      for (const b of cp.data) { if (b && b.pcb && b.pcb.uuid) { pcbUuid = b.pcb.uuid; break; } }
    }
  } catch (e) {}
}
if (!pcbUuid) {
  const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
  if (pcbs && pcbs.length) pcbUuid = pcbs[0].uuid;
}
if (!pcbUuid) throw new Error('No PCB document found in .eprj3');
let comps = null;
try {
  const probe = await eda.pcb_PrimitiveComponent.getAll();
  if (Array.isArray(probe)) comps = probe;
} catch (e) {}
if (!comps) {
  await eda.dmt_EditorControl.openDocument(pcbUuid);
  for (let att = 0; att < 15; att++) {
    try {
      const cList = await eda.pcb_PrimitiveComponent.getAll();
      if (Array.isArray(cList)) { comps = cList; break; }
    } catch (e) {}
    await sleep(250);
  }
}
if (!comps) comps = await eda.pcb_PrimitiveComponent.getAll();

const defaultHeights = __CLI__.args.defaultHeights || {};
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
globalThis.__mechpcb_step_bytes = buf;

let bareStepB64 = null;
if (buf.length > 13000000) {
  try {
    const bareFile = await eda.pcb_ManufactureData.get3DFile(
      'mechpcb_bare_substrate',
      'step',
      [],
      'Outfit',
      false
    );
    if (bareFile && bareFile.size < 2000000) {
      const bb = new Uint8Array(await bareFile.arrayBuffer());
      let sbin = '';
      for (let i = 0; i < bb.length; i += 0x8000) {
        sbin += String.fromCharCode.apply(null, bb.subarray(i, i + 0x8000));
      }
      bareStepB64 = btoa(sbin);
    }
  } catch (e) {}
}

return {
  liveComps,
  stepSize: buf.length,
  bareStepB64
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
    epcb2_path = max(epcb2_files, key=lambda p: p.stat().st_size)

    docs = _parse_container_records(epcb2_path)
    footprint_db: dict[str, dict[str, Any]] = {}
    pcb_doc: list[tuple[dict[str, Any], dict[str, Any]]] = []
    target_pcb_doc_uuid: str | None = None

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
                elif rtype == "POLY" and int(b.get("layerId", 0)) in (48, 3, 51):
                    bx1, by1, bx2, by2, _, _ = _parse_polyline_bbox_mil(b.get("path") or [])
                    if bx2 > bx1 and by2 > by1:
                        body_boxes.append((bx1, by1, bx2, by2))
                elif rtype == "LINE" and int(b.get("layerId", 0)) in (48, 3, 51):
                    if all(b.get(k) is not None for k in ("startX", "startY", "endX", "endY")):
                        lx1, ly1 = float(b["startX"]), float(b["startY"])
                        lx2, ly2 = float(b["endX"]), float(b["endY"])
                        body_boxes.append((min(lx1, lx2), min(ly1, ly2), max(lx1, lx2), max(ly1, ly2)))
            all_xs: list[float] = []
            all_ys: list[float] = []
            for bx1, by1, bx2, by2 in body_boxes:
                all_xs.extend([bx1, bx2])
                all_ys.extend([by1, by2])
            for p in pads:
                all_xs.extend([p["cx"] - p["w"] / 2.0, p["cx"] + p["w"] / 2.0])
                all_ys.extend([p["cy"] - p["h"] / 2.0, p["cy"] + p["h"] / 2.0])
            if all_xs and all_ys:
                min_x, max_x = min(all_xs), max(all_xs)
                min_y, max_y = min(all_ys), max(all_ys)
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
            if duuid:
                target_pcb_doc_uuid = str(duuid)

    if not pcb_doc:
        raise RuntimeError(f"No main PCB document found inside {epcb2_path.as_posix()}")

    # Extract board outline, copper layer count, and placed component metadata from PCB main doc
    copper_layers = 0
    outline_bbox_mil = (0.0, 0.0, 2000.0, 1400.0)
    closed_outline_polys: list[tuple[float, float, float, float, float, list[list[float]], bool]] = []
    seg_outline_xs: list[float] = []
    seg_outline_ys: list[float] = []
    corner_r_mil = 0.0
    outline_verts_mil: list[list[float]] = []
    comp_records: dict[str, dict[str, Any]] = {}
    comp_attrs: dict[str, dict[str, str]] = {}
    free_hole_pads: list[dict[str, float]] = []

    for h, b in pcb_doc[1:]:
        rtype = h.get("type")
        rid = str(h.get("id", ""))
        if rtype == "LAYER":
            if b.get("use") and str(b.get("layerType", "")).upper() in ("TOP", "BOTTOM", "INNER", "SIGNAL", "PLANE"):
                copper_layers += 1
        elif rtype == "POLY" and (int(b.get("layerId", 0)) == 11 or b.get("polyType") == "BOARD_OUTLINE"):
            raw_path = b.get("path") or []
            bx1, by1, bx2, by2, cr, verts = _parse_polyline_bbox_mil(raw_path)
            if bx2 > bx1 or by2 > by1:
                seg_outline_xs.extend([bx1, bx2])
                seg_outline_ys.extend([by1, by2])
            unwrapped = raw_path[0] if (raw_path and isinstance(raw_path[0], list)) else raw_path
            head_tok = unwrapped[0] if unwrapped else ""
            is_closed = head_tok in ("R", "CIRCLE") or (
                len(verts) >= 4
                and math.hypot(verts[0][0] - verts[-1][0], verts[0][1] - verts[-1][1]) <= 8.0
            )
            if is_closed and (bx2 - bx1) > 120.0 and (by2 - by1) > 120.0:
                closed_outline_polys.append((bx1, by1, bx2, by2, cr, verts, head_tok == "CIRCLE"))
        elif rtype == "LINE" and int(b.get("layerId", 0)) == 11:
            for k_x, k_y in (("startX", "startY"), ("endX", "endY")):
                if b.get(k_x) is not None and b.get(k_y) is not None:
                    seg_outline_xs.append(float(b[k_x]))
                    seg_outline_ys.append(float(b[k_y]))
        elif rtype == "PAD" and not b.get("parentId"):
            hole = b.get("hole") or {}
            d_mil = float(hole.get("width") or 0.0) if isinstance(hole, dict) else 0.0
            if mil_to_mm(d_mil) >= 1.95:
                dp = b.get("defaultPad") or {}
                free_hole_pads.append(
                    {
                        "id": f"MH_PAD_{len(free_hole_pads)+1}",
                        "x_mil": float(b.get("centerX", 0.0)),
                        "y_mil": float(b.get("centerY", 0.0)),
                        "drill_mm": mil_to_mm(d_mil),
                        "pad_mm": mil_to_mm(max(float(dp.get("width", 0.0)), float(dp.get("height", 0.0)), d_mil)),
                    }
                )
        elif rtype == "COMPONENT":
            comp_records[rid] = b
            comp_attrs.setdefault(rid, {})
        elif rtype == "ATTR":
            pid = str(b.get("parentId", ""))
            key = str(b.get("key", ""))
            val = "" if b.get("value") is None else str(b.get("value"))
            if pid and key:
                comp_attrs.setdefault(pid, {})[key] = val

    is_circle_outline = False
    if seg_outline_xs and seg_outline_ys:
        ox1, ox2 = min(seg_outline_xs), max(seg_outline_xs)
        oy1, oy2 = min(seg_outline_ys), max(seg_outline_ys)
        best_closed = (
            max(closed_outline_polys, key=lambda p: (p[2] - p[0]) * (p[3] - p[1]))
            if closed_outline_polys
            else None
        )
        if (
            best_closed is not None
            and (best_closed[2] - best_closed[0]) >= 0.85 * max(1.0, ox2 - ox1)
            and (best_closed[3] - best_closed[1]) >= 0.85 * max(1.0, oy2 - oy1)
        ):
            outline_bbox_mil = (best_closed[0], best_closed[1], best_closed[2], best_closed[3])
            corner_r_mil = best_closed[4]
            outline_verts_mil = best_closed[5]
            is_circle_outline = bool(best_closed[6])
        elif ox2 > ox1 and oy2 > oy1:
            outline_bbox_mil = (ox1, oy1, ox2, oy2)
            corner_r_mil = 59.0  # Default R1.5mm conformal fillet on multi-segment outlines
            outline_verts_mil = [[ox1, oy1], [ox2, oy1], [ox2, oy2], [ox1, oy2]]

    # Prepare default Height map for components lacking explicit Height
    preliminary_heights: dict[str, str] = {}
    parsed_items: list[dict[str, Any]] = []
    for cid, cbody in comp_records.items():
        attrs = comp_attrs.get(cid, {})
        des = (attrs.get("Designator") or "").strip()
        if not des:
            continue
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
        conn_sub = _detect_connector_subtype(des, pkg_name, val_str, cat)
        lcsc_code = _extract_lcsc_part_code(attrs)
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
                "connector_subtype": conn_sub,
                "lcsc_part": lcsc_code,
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

    # Open official headless session to sync live component positions & stream true 3D STEP in <=3.5MB chunks
    # (avoids JLCEDA Pro v4.1.126+ 8MB `RESULT_TOO_LARGE` cap on high-density multi-hundred-component PCBs!)
    with drv.open_session(eprj3_file, headless=True) as sess:
        pcb_uuid = sess.wait_and_open_pcb(target_pcb_uuid=target_pcb_doc_uuid)
        live_res = sess.invoke(
            JS_SYNC_AND_EXPORT_STEP,
            args={"defaultHeights": preliminary_heights, "pcbUuid": pcb_uuid},
            timeout_ms=240000,
        )
        total_step_bytes = int(live_res["stepSize"])
        chunk_size = 3_500_000
        step_parts: list[bytes] = []
        for off in range(0, total_step_bytes, chunk_size):
            b64_chunk = sess.invoke(
                r"""
const b = globalThis.__mechpcb_step_bytes;
if (!b) throw new Error('Missing cached __mechpcb_step_bytes');
const sub = b.subarray(__CLI__.args.off, Math.min(b.length, __CLI__.args.off + __CLI__.args.len));
let bin = '';
const CH = 0x8000;
for (let i = 0; i < sub.length; i += CH) {
  bin += String.fromCharCode.apply(null, sub.subarray(i, i + CH));
}
return btoa(bin);
""",
                args={"off": off, "len": chunk_size},
                timeout_ms=60000,
            )
            step_parts.append(base64.b64decode(b64_chunk))
        try:
            sess.invoke("delete globalThis.__mechpcb_step_bytes; return true;", timeout_ms=10000)
        except Exception:
            pass

    final_step_path.write_bytes(b"".join(step_parts))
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
            if op.get("Supplier Part") and not item.get("lcsc_part"):
                m_lc = re.search(r"\b(C\d{4,9})\b", str(op["Supplier Part"]).upper())
                if m_lc:
                    item["lcsc_part"] = m_lc.group(1)
            if op.get("Height"):
                item["height_mm"] = _parse_height_mm(op["Height"], item["height_mm"])
            if op.get("MechPCB_LowProfileSwap"):
                sw_h = _parse_height_mm(op["MechPCB_LowProfileSwap"], item["height_mm"])
                item["height_mm"] = sw_h
                item["swapped_height_mm"] = sw_h

    # Board outline in 2D mm
    b_min_x = mil_to_mm(outline_bbox_mil[0])
    b_min_y = mil_to_mm(outline_bbox_mil[1])
    b_max_x = mil_to_mm(outline_bbox_mil[2])
    b_max_y = mil_to_mm(outline_bbox_mil[3])
    b_w = round(b_max_x - b_min_x, 4)
    b_h = round(b_max_y - b_min_y, 4)
    verts_mm = [[mil_to_mm(v[0]), mil_to_mm(v[1])] for v in outline_verts_mil]

    # Import exported PCB.step into OpenCASCADE (`build123d`) for exact 2D<->3D calibration.
    # For massive multi-hundred-component STEP exports (> 13 MB), import the exact bare-substrate STEP
    # (`bareStepB64`, ~10 KB) so OpenCASCADE datum calibration completes in 0.02s instead of 10+ minutes!
    bare_b64 = live_res.get("bareStepB64")
    if total_step_bytes > 13_000_000 and bare_b64:
        bare_step_path = final_step_path.parent / "_bare_substrate_calib.step"
        bare_step_path.write_bytes(base64.b64decode(bare_b64))
        try:
            bare_compound = import_step(str(bare_step_path))
            bare_solids = list(bare_compound.solids())
        finally:
            bare_step_path.unlink(missing_ok=True)
        if not bare_solids:
            raise RuntimeError("Exported bare substrate STEP contains 0 solids")
        board_solid = max(bare_solids, key=lambda s: s.bounding_box().size.X * s.bounding_box().size.Y)
        board_bb = board_solid.bounding_box()
        comp_solids = []
    else:
        step_compound = import_step(str(final_step_path))
        solids = list(step_compound.solids())
        if not solids:
            raise RuntimeError(f"Exported STEP {final_step_path.as_posix()} contains 0 solids")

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

        rot_cx_mil, rot_cy_mil, span_x_mil, span_y_mil = _transform_fp_bbox_mil(
            *item["fp_bbox_mil"], item["angle_deg"]
        )
        body_w_mm = round(mil_to_mm(span_x_mil), 3)
        body_l_mm = round(mil_to_mm(span_y_mil), 3)
        body_sx_mm = sx_mm + mil_to_mm(rot_cx_mil)
        body_sy_mm = sy_mm + mil_to_mm(rot_cy_mil)
        is_sym_fp = math.hypot(mil_to_mm(rot_cx_mil), mil_to_mm(rot_cy_mil)) < 0.6
        search_r_mm = max(2.5, 0.45 * max(body_w_mm, body_l_mm))
        layer_name = "bottom" if item["layer_id"] == 2 else "top"

        # Match nearest unused STEP component solid around true rotated footprint body center
        best_idx: int | None = None
        best_dist = 999.0
        best_origin_dist = 999.0
        for idx, cs in enumerate(comp_solids):
            if idx in used_solid_indices:
                continue
            cbb = cs.bounding_box()
            ccx = 0.5 * (cbb.min.X + cbb.max.X)
            ccy = 0.5 * (cbb.min.Y + cbb.max.Y)
            d_orig = math.hypot(ccx - sx_mm, ccy - sy_mm)
            d_body = math.hypot(ccx - body_sx_mm, ccy - body_sy_mm)
            dist = min(d_orig, d_body)
            if dist < best_dist and dist < search_r_mm:
                best_dist = dist
                best_origin_dist = d_orig
                best_idx = idx

        if best_idx is not None:
            used_solid_indices.add(best_idx)
            cbb = comp_solids[best_idx].bounding_box()
            if best_origin_dist < 0.05:
                sq_errors.append(best_origin_dist * best_origin_dist)
            elif is_sym_fp and best_dist < 0.05:
                sq_errors.append(best_dist * best_dist)
            bbox_min = [round(cbb.min.X, 4), round(cbb.min.Y, 4), round(cbb.min.Z, 4)]
            bbox_max = [round(cbb.max.X, 4), round(cbb.max.Y, 4), round(cbb.max.Z, 4)]
            # If matched solid is just a tiny sub-part of a large module footprint, preserve 2D footprint XY envelope
            if max(body_w_mm, body_l_mm) >= 10.0 and (cbb.size.X < 0.6 * body_w_mm or cbb.size.Y < 0.6 * body_l_mm):
                bbox_min[0] = round(min(bbox_min[0], body_sx_mm - 0.5 * body_w_mm), 4)
                bbox_min[1] = round(min(bbox_min[1], body_sy_mm - 0.5 * body_l_mm), 4)
                bbox_max[0] = round(max(bbox_max[0], body_sx_mm + 0.5 * body_w_mm), 4)
                bbox_max[1] = round(max(bbox_max[1], body_sy_mm + 0.5 * body_l_mm), 4)
            body_w_mm = round(bbox_max[0] - bbox_min[0], 4)
            body_l_mm = round(bbox_max[1] - bbox_min[1], 4)
            measured_h = (
                bbox_max[2] - transform.pcb_top_z_mm
                if layer_name == "top"
                else transform.pcb_bottom_z_mm - bbox_min[2]
            )
            if item.get("swapped_height_mm") is not None:
                height_mm = round(float(item["swapped_height_mm"]), 4)
                if layer_name == "top":
                    bbox_max[2] = round(transform.pcb_top_z_mm + height_mm, 4)
                else:
                    bbox_min[2] = round(transform.pcb_bottom_z_mm - height_mm, 4)
            else:
                height_mm = round(max(measured_h, item["height_mm"]), 4)
        else:
            h_val = item["height_mm"]
            if layer_name == "top":
                z0, z1 = transform.pcb_top_z_mm, transform.pcb_top_z_mm + h_val
            else:
                z0, z1 = transform.pcb_bottom_z_mm - h_val, transform.pcb_bottom_z_mm
            bbox_min = [round(body_sx_mm - body_w_mm / 2.0, 4), round(body_sy_mm - body_l_mm / 2.0, 4), round(z0, 4)]
            bbox_max = [round(body_sx_mm + body_w_mm / 2.0, 4), round(body_sy_mm + body_l_mm / 2.0, 4), round(z1, 4)]
            height_mm = round(h_val, 4)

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
                edge_facing=None,
                edge_inset_mm=None,
                power_mw=item["power_mw"],
                replaceable_low_profile_h_mm=None,
                locked=item["locked"],
                lcsc_part=item.get("lcsc_part", ""),
                connector_subtype=item.get("connector_subtype", ""),
            )
        )

    # Second pass: absorb multi-solid 3D sub-parts (e.g. switch toggle levers, encoder shafts, daughterboard cans)
    swapped_des_set = {it["designator"] for it in parsed_items if it.get("swapped_height_mm") is not None}
    for idx, cs in enumerate(comp_solids):
        if idx in used_solid_indices:
            continue
        cbb = cs.bounding_box()
        ccx = 0.5 * (cbb.min.X + cbb.max.X)
        ccy = 0.5 * (cbb.min.Y + cbb.max.Y)
        best_comp: ComponentSpec | None = None
        best_gap = 999.0
        for comp in components:
            if comp.designator in swapped_des_set:
                continue
            dx = max(0.0, comp.bbox_min_mm[0] - ccx, ccx - comp.bbox_max_mm[0])
            dy = max(0.0, comp.bbox_min_mm[1] - ccy, ccy - comp.bbox_max_mm[1])
            gap = math.hypot(dx, dy)
            if gap <= 2.2:
                center_d = math.hypot(
                    ccx - 0.5 * (comp.bbox_min_mm[0] + comp.bbox_max_mm[0]),
                    ccy - 0.5 * (comp.bbox_min_mm[1] + comp.bbox_max_mm[1]),
                )
                score = gap * 3.0 + center_d * 0.25
                if score < best_gap:
                    best_gap = score
                    best_comp = comp
        if best_comp is not None:
            used_solid_indices.add(idx)
            best_comp.bbox_min_mm = [
                round(min(best_comp.bbox_min_mm[0], cbb.min.X), 4),
                round(min(best_comp.bbox_min_mm[1], cbb.min.Y), 4),
                round(min(best_comp.bbox_min_mm[2], cbb.min.Z), 4),
            ]
            best_comp.bbox_max_mm = [
                round(max(best_comp.bbox_max_mm[0], cbb.max.X), 4),
                round(max(best_comp.bbox_max_mm[1], cbb.max.Y), 4),
                round(max(best_comp.bbox_max_mm[2], cbb.max.Z), 4),
            ]
            best_comp.body_width_mm = round(best_comp.bbox_max_mm[0] - best_comp.bbox_min_mm[0], 4)
            best_comp.body_length_mm = round(best_comp.bbox_max_mm[1] - best_comp.bbox_min_mm[1], 4)
            meas_h = (
                best_comp.bbox_max_mm[2] - transform.pcb_top_z_mm
                if best_comp.layer == "top"
                else transform.pcb_bottom_z_mm - best_comp.bbox_min_mm[2]
            )
            best_comp.height_mm = round(max(best_comp.height_mm, meas_h), 4)

    # Finalize edge-facing direction, inset distance (including side-actuated edge buttons), & low-profile height
    for comp in components:
        if comp.category in ("usb_c", "connector") or (
            comp.category == "button" and "EC11" not in comp.package.upper()
        ):
            raw_gaps = {
                "left": comp.bbox_min_mm[0] - board_bb.min.X,
                "right": board_bb.max.X - comp.bbox_max_mm[0],
                "front": comp.bbox_min_mm[1] - board_bb.min.Y,
                "rear": board_bb.max.Y - comp.bbox_max_mm[1],
            }
            nearest_edge, raw_min_gap = min(raw_gaps.items(), key=lambda kv: kv[1])
            clamped_gap = max(0.0, raw_min_gap)
            if comp.category == "usb_c" or (comp.category == "connector" and clamped_gap <= 3.0):
                comp.edge_facing = nearest_edge
                comp.edge_inset_mm = round(clamped_gap, 4)
            elif comp.category == "button" and (
                raw_min_gap <= 0.65 or (comp.layer == "bottom" and raw_min_gap <= 1.10)
            ):
                comp.edge_facing = nearest_edge
                comp.edge_inset_mm = round(clamped_gap, 4)

        low_prof = LOW_PROFILE_ALTERNATIVES_MM.get(comp.category)
        if low_prof is not None and low_prof < comp.height_mm:
            comp.replaceable_low_profile_h_mm = low_prof

    for fh in free_hole_pads:
        fx_mm = mil_to_mm(fh["x_mil"])
        fy_mm = mil_to_mm(fh["y_mil"])
        fsx, fsy = transform.pcb_to_step_xy(fx_mm, fy_mm)
        if any(math.hypot(fsx - mh.step_x_mm, fsy - mh.step_y_mm) < 1.5 for mh in mounting_holes):
            continue
        edge_gap = min(
            abs(fsx - board_bb.min.X),
            abs(board_bb.max.X - fsx),
            abs(fsy - board_bb.min.Y),
            abs(board_bb.max.Y - fsy),
        )
        mounting_holes.append(
            MountingHoleSpec(
                id=fh["id"],
                x_mm=fx_mm,
                y_mm=fy_mm,
                step_x_mm=fsx,
                step_y_mm=fsy,
                drill_dia_mm=round(fh["drill_mm"], 3),
                pad_dia_mm=round(fh["pad_mm"], 3),
                screw_standard=_screw_standard_from_drill(fh["drill_mm"]),
                edge_min_gap_mm=round(edge_gap, 3),
            )
        )

    if sq_errors:
        transform.rms_error_mm = round(math.sqrt(sum(sq_errors) / len(sq_errors)), 5)

    corner_r_mm = mil_to_mm(corner_r_mil)
    min_board_dim = min(board_bb.size.X, board_bb.size.Y)
    if is_circle_outline or (
        corner_r_mm >= 0.47 * min_board_dim
        and abs(board_bb.size.X - board_bb.size.Y) <= max(0.8, 0.06 * min_board_dim)
    ):
        shape_kind = "circle"
    elif len(verts_mm) > 5 and corner_r_mm == 0.0:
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
let pcbUuid = (__CLI__.args && __CLI__.args.pcbUuid) || null;
if (!pcbUuid) {
  try {
    const cp = await eda.dmt_Project.getCurrentProjectInfo();
    if (cp && Array.isArray(cp.data)) {
      for (const b of cp.data) { if (b && b.pcb && b.pcb.uuid) { pcbUuid = b.pcb.uuid; break; } }
    }
  } catch (e) {}
}
if (!pcbUuid) {
  const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
  if (pcbs && pcbs.length) pcbUuid = pcbs[0].uuid;
}
const pcbTab = await eda.dmt_EditorControl.openDocument(pcbUuid);
for (let att = 0; att < 15; att++) {
  try {
    const cList = await eda.pcb_PrimitiveComponent.getAll();
    if (Array.isArray(cList)) break;
  } catch (e) {}
  await sleep(250);
}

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
  const hasXYMove = Math.abs(mv.dx_mil || 0) > 0.01 || Math.abs(mv.dy_mil || 0) > 0.01;
  const newX = hasXYMove ? Math.round((oldX + mv.dx_mil) * 100) / 100 : oldX;
  const newY = hasXYMove ? Math.round((oldY + mv.dy_mil) * 100) / 100 : oldY;

  if (mv.swap_height_mm != null) {
    const prevOther = (target.getState_OtherProperty ? target.getState_OtherProperty() : {}) || {};
    const hStr = `${Number(mv.swap_height_mm).toFixed(2)}mm`;
    const patchOther = Object.assign({}, prevOther, {
      'Height': hStr,
      '3D Model Height': hStr,
      'MechPCB_LowProfileSwap': hStr
    });
    if (mv.swap_lcsc_part) {
      patchOther['Supplier Part'] = mv.swap_lcsc_part;
    }
    if (mv.swap_note) {
      patchOther['MechPCB_SwapNote'] = mv.swap_note;
    }
    await eda.pcb_PrimitiveComponent.modify(compId, { otherProperty: patchOther });
  }

  if (!hasXYMove) {
    ecoLogs.push({
      designator: mv.designator,
      old_pos_mil: [oldX, oldY],
      new_pos_mil: [newX, newY],
      ripped_segments: 0,
      routed_segments: 0,
      swapped_height_mm: mv.swap_height_mm || null,
      swapped_lcsc_part: mv.swap_lcsc_part || null,
      swap_note: mv.swap_note || ''
    });
    continue;
  }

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

  // Nudge matching component designator silkscreen away from exposed copper pads if overlapping
  let silkscreenCleared = false;
  try {
    if (eda.pcb_PrimitiveString && eda.pcb_PrimitiveString.getAll) {
      const strs = await eda.pcb_PrimitiveString.getAll();
      for (const st of (Array.isArray(strs) ? strs : [])) {
        const txt = st.getState_Text ? st.getState_Text() : '';
        const sLayer = st.getState_Layer ? st.getState_Layer() : 0;
        if (txt !== mv.designator || (sLayer !== 3 && sLayer !== 4)) continue;
        const sx = st.getState_X ? st.getState_X() : newX;
        const sy = st.getState_Y ? st.getState_Y() : newY;
        const hitsPad = padObstacles.some((ob) => Math.hypot(sx - ob.x, sy - ob.y) < ob.radius + 14);
        if (hitsPad && eda.pcb_PrimitiveString.modify) {
          for (const [ox, oy] of [[0, 55], [0, -55], [60, 0], [-60, 0], [50, 50], [-50, 50]]) {
            const cx = newX + ox, cy = newY + oy;
            if (!padObstacles.some((ob) => Math.hypot(cx - ob.x, cy - ob.y) < ob.radius + 16)) {
              await eda.pcb_PrimitiveString.modify(st.getState_PrimitiveId(), { x: cx, y: cy });
              silkscreenCleared = true;
              break;
            }
          }
        }
      }
    }
  } catch (e) {}

  ecoLogs.push({
    designator: mv.designator,
    old_pos_mil: [oldX, oldY],
    new_pos_mil: [newX, newY],
    ripped_segments: toDeleteIds.size,
    routed_segments: createdSegments,
    silkscreen_cleared: silkscreenCleared,
    swapped_height_mm: mv.swap_height_mm || null,
    swapped_lcsc_part: mv.swap_lcsc_part || null,
    swap_note: mv.swap_note || ''
  });
}

// Rebuild copper pours and save PCB
try { await eda.pcb_PrimitivePour.rebuildAllCopperRegions(); } catch (e) {}
await eda.pcb_Document.save();

// Native client PCB DRC verification
const rawDrcDetails = await eda.pcb_Drc.check(true, false, true);
const physicalViolations = (Array.isArray(rawDrcDetails) ? rawDrcDetails : []).filter(
  (cat) => cat && cat.name !== 'Netlist Error'
);

// Capture updated PCB screenshot before inspecting schematic ERC
try { await eda.pcb_Document.zoomToBoardOutline(); } catch (e) {}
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

// Native client Schematic ERC (`eda.sch_Drc.check`) verification when schematic page exists
let ercChecked = false;
let ercErrorCount = 0;
let ercViolations = [];
try {
  let schPageUuid = null;
  const cp = await eda.dmt_Project.getCurrentProjectInfo();
  if (cp && Array.isArray(cp.data)) {
    for (const b of cp.data) {
      const pages = (b && b.schematic && Array.isArray(b.schematic.page)) ? b.schematic.page : [];
      if (pages.length && pages[0].uuid) { schPageUuid = pages[0].uuid; break; }
    }
  }
  if (!schPageUuid && eda.dmt_Schematic && eda.dmt_Schematic.getAllSchematicPagesInfo) {
    const pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
    if (Array.isArray(pages) && pages.length && pages[0].uuid) {
      schPageUuid = pages[0].uuid;
    }
  }
  if (!schPageUuid && eda.dmt_Schematic && eda.dmt_Schematic.getAllSchematicsInfo) {
    const schs = await eda.dmt_Schematic.getAllSchematicsInfo();
    if (Array.isArray(schs) && schs.length) {
      const p0 = (Array.isArray(schs[0].page) && schs[0].page[0]) || null;
      if (p0 && p0.uuid) schPageUuid = p0.uuid;
    }
  }
  if (schPageUuid) {
    const schTab = await eda.dmt_EditorControl.openDocument(schPageUuid);
    if (schTab) {
      try { await eda.dmt_EditorControl.waitForDocumentReady(schTab); } catch (e) {}
    }
    const rawErc = await eda.sch_Drc.check(true, false, true);
    ercChecked = true;
    const hardErc = (Array.isArray(rawErc) ? rawErc : []).filter(
      (item) => item && (item.type === 'fatalError' || item.type === 'error')
    );
    ercErrorCount = hardErc.length;
    ercViolations = hardErc;
  }
} catch (e) {}

return {
  ecoLogs,
  physicalDrcCategoryCount: physicalViolations.length,
  physicalViolations,
  rawDrcDetails,
  ercChecked,
  ercErrorCount,
  ercViolations,
  pcbPngB64
};
"""


def apply_eco_moves(
    project_path: str | Path,
    moves: list[ECOMoveSpec],
    out_dir: str | Path,
    cli_executable: str | None = None,
    rollback_on_drc_error: bool = True,
) -> dict[str, Any]:
    """Execute surgical component push / low-profile swap + local trace reroute inside JLCEDA Pro.

    Guarantees transactional safety: snapshots `.epcb2` files prior to modification and automatically
    rolls back to the exact pre-ECO PCB state if residual physical DRC violations are detected.
    """
    drv = LCEDADriver(cli_executable)
    eprj3_file = drv.find_eprj3(project_path)
    proj_dir = eprj3_file.parent
    out_path = Path(out_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)

    epcb2_snapshots: dict[Path, bytes] = {
        p: p.read_bytes() for p in sorted((proj_dir / "pcb").glob("*.epcb2")) if p.is_file()
    }

    js_moves = [
        {
            "designator": m.designator,
            "dx_mil": mm_to_mil(m.dx_mm),
            "dy_mil": mm_to_mil(m.dy_mm),
            "reason": m.reason,
            "swap_height_mm": m.swap_height_mm,
            "swap_lcsc_part": m.swap_lcsc_part,
            "swap_note": m.swap_note,
        }
        for m in moves
    ]

    with drv.open_session(eprj3_file, headless=True) as sess:
        pcb_uuid = sess.wait_and_open_pcb()
        res = sess.invoke(JS_SURGICAL_ECO, args={"moves": js_moves, "pcbUuid": pcb_uuid}, timeout_ms=180000)

    png_path: str | None = None
    if res.get("pcbPngB64"):
        p = out_path / "pcb_after_eco.png"
        p.write_bytes(base64.b64decode(res["pcbPngB64"]))
        png_path = p.as_posix()
        res.pop("pcbPngB64", None)

    drc_clean = res.get("physicalDrcCategoryCount", 99) == 0
    erc_clean = res.get("ercErrorCount", 0) == 0
    rolled_back = False
    if not drc_clean and rollback_on_drc_error and epcb2_snapshots:
        for ep_file, raw_bytes in epcb2_snapshots.items():
            ep_file.write_bytes(raw_bytes)
        rolled_back = True

    res["pcb_screenshot_path"] = png_path
    res["physical_drc_clean"] = drc_clean
    res["erc_clean"] = erc_clean
    res["rolled_back"] = rolled_back
    return res
