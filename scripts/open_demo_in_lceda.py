"""Safely open MechPCB Studio's verified `.eprj3` boards (with backfilled 3D Shell preview)
inside a visible JLCEDA Pro desktop window (`--headless false`) for live inspection or video recording.

Never touches existing `origin == "user"` sessions.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, (REPO_ROOT / "src").as_posix())

from mechpcb.lceda_driver import LCEDADriver  # noqa: E402

PRESETS: dict[str, Path] = {
    "case01": REPO_ROOT / "examples/case01_555_breathing/iter1_eco_resolved/breathing-led-555/breathing-led-555.eprj3",
    "case02": REPO_ROOT / "examples/case02_oled_control_panel/eprj3_with_3d_shell/oled-control-panel/oled-control-panel.eprj3",
    "case03a": REPO_ROOT / "examples/case03_trap_diagnosis_and_guard/subcase_a_traps/iter1_eco_resolved/trap-control-board/trap-control-board.eprj3",
}


def main() -> int:
    ap = argparse.ArgumentParser(description="Open a verified MechPCB .eprj3 + 3D Shell project in visible JLCEDA Pro.")
    ap.add_argument(
        "--case",
        choices=sorted(PRESETS.keys()),
        default="case02",
        help="Which verified benchmark project to open in visible JLCEDA Pro (default: case02)",
    )
    args = ap.parse_args()

    target = PRESETS[args.case].resolve()
    if not target.is_file():
        print(f"Target .eprj3 not found: {target.as_posix()}", file=sys.stderr)
        return 1

    drv = LCEDADriver()
    resp = drv._run_json(["open", "--path", target.as_posix(), "--headless", "false"], timeout_sec=60.0)["value"]
    sid = resp["sessionId"]

    # Automatically open the PCB tab and zoom to board outline for immediate screen recording
    drv.invoke(
        session_id=sid,
        code=r"""
async function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }
try { await eda.dmt_Project.waitForReady(); } catch (e) {}
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
if (pcbs && pcbs.length) {
  await eda.dmt_EditorControl.openDocument(pcbs[0].uuid);
  await sleep(900);
  try { await eda.pcb_Document.zoomToBoardOutline(); } catch (e) {}
}
return { ok: true, openedPcb: pcbs && pcbs.length ? pcbs[0].uuid : null };
""",
    )
    print(
        json.dumps(
            {
                "ok": True,
                "case": args.case,
                "sessionId": sid,
                "eprj3": target.as_posix(),
                "tip": "在嘉立创EDA专业版顶部菜单点击【视图 -> 3D预览 / 3D外壳预览】即可实时旋转展示整机板壳装配效果！录屏结束后可运行 `lceda-pro session close --session "
                + sid
                + " --destroy` 关闭该演示会话。",
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
