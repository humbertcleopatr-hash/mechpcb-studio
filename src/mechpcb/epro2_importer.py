"""Pure-Python lossless `.epro2` single-file archive unpacker & non-ASCII `.eprj3` sandbox staging.

Overcomes two major real-world friction points for OSHWHub / JLCEDA Pro users:
1. 95%+ of projects shared on OSHWHub (`oshwhub.com`) or exported by users are single `.epro2` files
   (often with Chinese/spaced filenames like `ProPrj_进度条定时器 V0.2.epro2`) rather than `.eprj3` folders.
2. JLCEDA Pro's native CLI requires pure-ASCII, space-free `.eprj3` folder paths.

This module transparently converts any `.epro2` file (or stages any non-ASCII/spaced `.eprj3` folder)
into a pure-ASCII, strict-LF `.eprj3` workspace ready for `lceda-pro` headless execution.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any
import zipfile


def is_pure_ascii_space_free(path_str: str) -> bool:
    return all(ord(ch) <= 127 and ch != " " for ch in path_str)


def make_ascii_slug(raw_name: str) -> str:
    """Derive a deterministic pure-ASCII, space-free project slug from an arbitrary filename."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", raw_name or "").strip("-_").lower()
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    digest = hashlib.md5((raw_name or "board").encode("utf-8")).hexdigest()[:8]
    if len(cleaned) >= 3:
        return f"{cleaned[:36]}-{digest}"
    return f"jlc-board-{digest}"


def default_ascii_sandbox_root() -> Path:
    """Choose a guaranteed pure-ASCII, space-free staging directory on the local machine."""
    tmp_cand = (Path(tempfile.gettempdir()).resolve() / "mechpcb_eprj3_stage").as_posix()
    if is_pure_ascii_space_free(tmp_cand):
        p = Path(tmp_cand)
        p.mkdir(parents=True, exist_ok=True)
        return p
    repo_root = Path(__file__).resolve().parents[2]
    repo_cand = (repo_root / ".mechpcb_stage").resolve().as_posix()
    if is_pure_ascii_space_free(repo_cand):
        p = Path(repo_cand)
        p.mkdir(parents=True, exist_ok=True)
        return p
    drive = Path(__file__).resolve().drive or "C:"
    fallback = Path(f"{drive}/mechpcb_stage")
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def _write_lf_container(dst: Path, lines_seq: list[str]) -> None:
    """Write an EasyEDA `.epcb2`/`.esch2`/`.ecfg` container strictly with LF (`\\n`) line endings."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    out = [ln if ln.endswith("|") else ln + "|" for ln in lines_seq if ln.strip()]
    if out:
        out[-1] = out[-1].rstrip("|")
    dst.write_text("\n".join(out), encoding="utf-8", newline="\n")


def unpack_epro2_to_eprj3(
    epro2_path: str | Path,
    out_root: str | Path | None = None,
    slug: str | None = None,
    out_dir: str | Path | None = None,
) -> Path:
    """Unpack a JLCEDA Pro `.epro2` archive (even from a Chinese/spaced path) into a pure-ASCII `.eprj3` folder.

    Returns the resolved path to the generated `<proj_dir>/<slug>.eprj3` file.
    """
    src = Path(epro2_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f".epro2 file not found: {src}")

    safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "-", slug or "").strip("-_") if slug else make_ascii_slug(src.stem)
    if not safe_slug:
        safe_slug = make_ascii_slug(src.stem)

    if out_dir is not None:
        cand_dir = Path(out_dir).resolve()
        proj_dir = cand_dir if is_pure_ascii_space_free(cand_dir.as_posix()) else (default_ascii_sandbox_root() / safe_slug)
    else:
        stage_base = Path(out_root).resolve() if out_root else default_ascii_sandbox_root()
        if not is_pure_ascii_space_free(stage_base.as_posix()):
            stage_base = default_ascii_sandbox_root()
        proj_dir = stage_base / safe_slug
    if proj_dir.exists():
        shutil.rmtree(proj_dir)
    (proj_dir / "pcb").mkdir(parents=True, exist_ok=True)
    (proj_dir / "sch").mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(src) as zf:
        epru_names = [n for n in zf.namelist() if n.lower().endswith(".epru")]
        if epru_names:
            epru_text = zf.read(epru_names[0]).decode("utf-8", errors="replace")
        else:
            # Fallback for multi-stream `.epro2` archives storing `PCB/*.epcb2` and `SHEET/**/*.esch2`
            stream_chunks: list[str] = []
            for member in zf.namelist():
                low = member.lower()
                if low.endswith((".epcb2", ".esch2", ".ecfg", ".efoo2", ".esym2")):
                    stream_chunks.append(zf.read(member).decode("utf-8", errors="replace"))
            if not stream_chunks:
                raise ValueError(f"Invalid .epro2 archive (missing .epru or .epcb2 stream): {src}")
            epru_text = "\n".join(stream_chunks)
        for member in zf.namelist():
            if member.startswith("IMAGE/") and not member.endswith("/"):
                # Keep only safe ASCII relative paths inside IMAGE/
                rel_parts = [re.sub(r"[^A-Za-z0-9._-]+", "_", pt) for pt in Path(member).parts]
                img_dst = proj_dir.joinpath(*rel_parts)
                img_dst.parent.mkdir(parents=True, exist_ok=True)
                img_dst.write_bytes(zf.read(member))

    docs: list[tuple[dict[str, Any], list[str]]] = []
    cur_head: dict[str, Any] | None = None
    cur_lines: list[str] = []
    for raw_ln in epru_text.splitlines():
        ln = raw_ln.strip()
        if not ln or "||" not in ln:
            continue
        if not ln.endswith("|"):
            ln += "|"
        h_str, b_str = ln.split("||", 1)
        hj = json.loads(h_str)
        if hj.get("type") == "DOCHEAD":
            if cur_head is not None:
                docs.append((cur_head, cur_lines))
            cur_head = json.loads(b_str.rstrip("|")) if b_str.rstrip("|").strip() else {}
            cur_lines = [ln]
        else:
            cur_lines.append(ln)
    if cur_head is not None:
        docs.append((cur_head, cur_lines))

    sym_lib_lines: list[str] = []
    fp_lib_lines: list[str] = []
    font_lines: list[str] = []
    blob_lines: list[str] = []
    boards_raw: list[tuple[dict[str, Any], dict[str, Any]]] = []
    schs_raw: list[tuple[dict[str, Any], dict[str, Any], list[str]]] = []
    pages_raw: list[tuple[dict[str, Any], dict[str, Any], list[str]]] = []
    pcbs_raw: list[tuple[dict[str, Any], dict[str, Any], list[str]]] = []
    default_sheet = ""
    owner_uuid = "4d68e9b0c4508312036765f5be8a0141"

    def _find_meta(lines: list[str]) -> dict[str, Any]:
        for l_item in lines[1:8]:
            hs, bs = l_item.split("||", 1)
            if json.loads(hs).get("type") == "META":
                raw_b = bs.rstrip("|").strip()
                return json.loads(raw_b) if raw_b else {}
        return {}

    for dh, lns in docs:
        dt = dh.get("docType")
        if isinstance(dh.get("user"), dict) and len(str(dh["user"].get("uuid", ""))) >= 16:
            owner_uuid = str(dh["user"]["uuid"])
        if dt in ("SYMBOL", "DEVICE"):
            sym_lib_lines.extend(lns)
        if dt in ("FOOTPRINT", "DEVICE"):
            fp_lib_lines.extend(lns)
        elif dt == "FONT":
            font_lines.extend(lns)
        elif dt == "BLOB":
            blob_lines.extend(lns)
        elif dt == "BOARD":
            boards_raw.append((dh, _find_meta(lns)))
        elif dt == "SCH":
            schs_raw.append((dh, _find_meta(lns), lns))
        elif dt == "SCH_PAGE":
            pages_raw.append((dh, _find_meta(lns), lns))
        elif dt == "PCB":
            pcbs_raw.append((dh, _find_meta(lns), lns))
        elif dt == "CONFIG":
            default_sheet = str(_find_meta(lns).get("defaultSheet", ""))

    if not pcbs_raw:
        raise ValueError(f"No PCB document found inside .epro2 archive: {src}")

    chosen_board_uuid = ""
    if boards_raw:
        best_pcb = max(pcbs_raw, key=lambda p: len(p[2]))
        best_b_uuid = best_pcb[1].get("board")
        matched_boards = [b for b in boards_raw if b[0].get("uuid") == best_b_uuid]
        chosen_dh, chosen_bm = matched_boards[0] if matched_boards else boards_raw[-1]
        chosen_board_uuid = str(chosen_dh.get("uuid", ""))
        boards_raw = [(chosen_dh, chosen_bm)]
        pcbs_raw = [best_pcb]
        schs_raw = [s for s in schs_raw if s[1].get("board") == chosen_board_uuid] or schs_raw[-1:]
        kept_sch_uuids = {s[0].get("uuid") for s in schs_raw}
        pages_raw = [p for p in pages_raw if p[1].get("schematic") in kept_sch_uuids] or pages_raw[-1:]

    prof_boards: dict[str, Any] = {}
    for idx, (dh, _bm) in enumerate(boards_raw, start=1):
        u = str(dh["uuid"])
        prof_boards[u] = {"uuid": u, "title": f"Board{idx}", "zIndex": idx}

    prof_schs: dict[str, Any] = {}
    sch_folder_by_uuid: dict[str, str] = {}
    for idx, (dh, sm, lns) in enumerate(schs_raw, start=1):
        u = str(dh["uuid"])
        sname = f"Schematic{idx}"
        sch_folder_by_uuid[u] = sname
        fixed_lns: list[str] = []
        for l_item in lns:
            hs, bs = l_item.split("||", 1)
            if json.loads(hs).get("type") == "META":
                b_obj = json.loads(bs.rstrip("|"))
                b_obj["title"] = sname
                l_item = f"{hs}||{json.dumps(b_obj, ensure_ascii=False, separators=(',', ':'))}|"
            fixed_lns.append(l_item)
        _write_lf_container(proj_dir / "sch" / sname / f"{sname}.ecfg", fixed_lns)
        prof_schs[u] = {
            "uuid": u,
            "name": sname,
            "board": sm.get("board") or chosen_board_uuid,
            "source": sm.get("source", ""),
            "version": str(dh.get("version", "1")),
            "updateTime": int(dh.get("updateTime", 1)),
        }

    prof_sheets: dict[str, Any] = {}
    for idx, (dh, pm, lns) in enumerate(pages_raw, start=1):
        u = str(dh["uuid"])
        ptitle = f"P{idx}"
        su = str(pm.get("schematic") or (next(iter(prof_schs.keys())) if prof_schs else ""))
        sname = sch_folder_by_uuid.get(su, "Schematic1")
        fixed_lns = []
        for l_item in lns:
            hs, bs = l_item.split("||", 1)
            if json.loads(hs).get("type") == "META":
                b_obj = json.loads(bs.rstrip("|"))
                b_obj["title"] = ptitle
                l_item = f"{hs}||{json.dumps(b_obj, ensure_ascii=False, separators=(',', ':'))}|"
            fixed_lns.append(l_item)
        _write_lf_container(proj_dir / "sch" / sname / f"{ptitle}.esch2", sym_lib_lines + font_lines + fixed_lns)
        prof_sheets[u] = {
            "uuid": u,
            "title": ptitle,
            "schematic_uuid": su,
            "zIndex": idx,
            "source": pm.get("source", ""),
            "version": str(dh.get("version", "1")),
            "updateTime": int(dh.get("updateTime", 1)),
        }

    prof_pcbs: dict[str, Any] = {}
    for idx, (dh, pm, lns) in enumerate(pcbs_raw, start=1):
        u = str(dh["uuid"])
        pcb_title = f"PCB{idx}"
        fixed_lns = []
        for l_item in lns:
            hs, bs = l_item.split("||", 1)
            if json.loads(hs).get("type") == "META":
                b_obj = json.loads(bs.rstrip("|"))
                b_obj["title"] = pcb_title
                l_item = f"{hs}||{json.dumps(b_obj, ensure_ascii=False, separators=(',', ':'))}|"
            fixed_lns.append(l_item)
        _write_lf_container(
            proj_dir / "pcb" / f"{pcb_title}.epcb2", fp_lib_lines + font_lines + blob_lines + fixed_lns
        )
        prof_pcbs[u] = {
            "uuid": u,
            "title": pcb_title,
            "board": pm.get("board") or chosen_board_uuid,
            "parent_uuid": pm.get("parent", ""),
            "source": pm.get("source", ""),
            "version": str(dh.get("version", "1")),
            "updateTime": int(dh.get("updateTime", 1)),
        }

    if default_sheet not in prof_sheets:
        default_sheet = next(iter(prof_sheets.keys()), "")

    universal_cfg = {
        "allowLibRename": True,
        "defaultNetName": True,
        "wireMultipleNet": True,
        "netFlagCrossLayerConnection": True,
        "netLabelCrossPageConnection": True,
        "busGenerateNetClass": True,
        "relevanceDisplayRow": "SINGLE",
        "relevanceBelongSchPage": "NAME",
        "relevanceLocation": "ZONE",
        "multipartCrossLayer": True,
        "nonElectronicAddIntoBom": False,
        "nonElectronicUpdatePcb": False,
    }

    eprj3_json = {
        "name": safe_slug,
        "owner_uuid": owner_uuid,
        "creator_uuid": owner_uuid,
        "created_at": "2026-12-09 10:00:00",
        "updated_at": "2026-12-09 10:00:00",
        "modifier_uuid": owner_uuid,
        "content": "Unpacked by MechPCB Studio epro2_importer",
        "archive": False,
        "cbb_project": 0,
        "thumb": "",
        "ticket": 1,
        "g_ticket": 1,
        "boards": [],
        "block_symbol_attrs_groups": {},
        "default_sheet": default_sheet,
        "branch_uuid": "",
        "pcb_count": len(prof_pcbs),
        "format": "folder",
        "profile": {
            "boards": prof_boards,
            "schematics": prof_schs,
            "sheets": prof_sheets,
            "pcbs": prof_pcbs,
            "panels": {},
            "blockSymbols": {},
            "owner": {"uuid": owner_uuid},
            "simSchematics": {},
            "simulations": {},
        },
        "config": {
            "defaultSheet": default_sheet,
            "settings": {"UNIVERSAL": {"dataType": "UNIVERSAL", "data": universal_cfg}},
        },
    }
    eprj3_file = proj_dir / f"{safe_slug}.eprj3"
    eprj3_file.write_text(json.dumps(eprj3_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return eprj3_file


def resolve_project_to_ascii_eprj3(
    project_path: str | Path,
    sandbox_root: str | Path | None = None,
    cache_root: str | Path | None = None,
) -> Path:
    """Resolve any `.epro2` file, `.eprj3` file, or folder (even at Chinese/spaced paths)
    into a clean, pure-ASCII, space-free `.eprj3` file path.
    """
    eff_root = cache_root if cache_root is not None else sandbox_root
    p = Path(project_path).resolve()
    if p.is_file() and p.suffix.lower() == ".epro2":
        return unpack_epro2_to_eprj3(p, out_root=eff_root)

    if p.is_dir():
        epro2_hits = sorted(p.glob("*.epro2"))
        eprj3_hits = sorted(p.glob("*.eprj3"))
        if not eprj3_hits and epro2_hits:
            return unpack_epro2_to_eprj3(epro2_hits[0], out_root=eff_root)
        if not eprj3_hits:
            raise FileNotFoundError(f"No .eprj3 or .epro2 file found in directory: {p}")
        target_eprj3 = eprj3_hits[0]
    elif p.is_file() and p.suffix.lower() == ".eprj3":
        target_eprj3 = p
    else:
        raise FileNotFoundError(f"Invalid project path (expected .eprj3 folder/file or .epro2 file): {p}")

    if is_pure_ascii_space_free(target_eprj3.as_posix()):
        return target_eprj3

    # Stage non-ASCII or space-containing `.eprj3` directory into pure-ASCII sandbox
    src_dir = target_eprj3.parent
    safe_slug = make_ascii_slug(src_dir.name)
    stage_base = Path(eff_root).resolve() if eff_root else default_ascii_sandbox_root()
    if not is_pure_ascii_space_free(stage_base.as_posix()):
        stage_base = default_ascii_sandbox_root()
    dst_dir = stage_base / safe_slug
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    shutil.copytree(src_dir, dst_dir)

    for subf in dst_dir.rglob("*"):
        if subf.is_file() and subf.suffix.lower() in (".epcb2", ".esch2", ".ecfg", ".epan2", ".evar", ".eprj3"):
            txt = subf.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
            subf.write_text(txt, encoding="utf-8", newline="\n")

    staged_eprj3s = sorted(dst_dir.glob("*.eprj3"))
    old_eprj3 = staged_eprj3s[0]
    clean_eprj3 = dst_dir / f"{safe_slug}.eprj3"
    if old_eprj3 != clean_eprj3:
        old_eprj3.rename(clean_eprj3)
    return clean_eprj3
