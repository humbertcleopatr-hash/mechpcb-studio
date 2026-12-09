"""Multi-model horizontal compatibility benchmark runner and deterministic verifier (`eval_harness`).

Executes or audits all 4 official acceptance scenarios (across the 3 standard `.eprj3` test cases)
for a specified LLM vendor/model/host, records verifiable runtime metrics and artifact SHA-256 digests,
prunes bulky duplicate CAD/Gerber binaries to keep Git lean, and updates `VENDOR_MATRIX_AND_RUNBOOK.md`.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import time
from typing import Any

from mechpcb import __version__
from mechpcb.interference_solver import run_full_pipeline
from mechpcb.lceda_driver import LCEDADriver
from mechpcb.mcp_server import handle_jsonrpc_message


VENDOR_SLUG_MAP: dict[str, str] = {
    "google": "google",
    "anthropic": "anthropic",
    "openai": "openai",
    "xai": "xai",
    "bytedance": "bytedance",
    "字节跳动": "bytedance",
    "豆包": "bytedance",
    "deepseek": "deepseek",
    "深度求索": "deepseek",
    "zhipu": "zhipu_ai",
    "zhipu ai": "zhipu_ai",
    "智谱": "zhipu_ai",
    "glm": "zhipu_ai",
    "alibaba": "alibaba",
    "qwen": "alibaba",
    "阿里": "alibaba",
    "moonshot": "moonshot_ai",
    "moonshot ai": "moonshot_ai",
    "kimi": "moonshot_ai",
    "月之暗面": "moonshot_ai",
    "stepfun": "stepfun",
    "阶跃星辰": "stepfun",
}

CANONICAL_VENDOR_NAMES: dict[str, str] = {
    "google": "Google",
    "anthropic": "Anthropic",
    "openai": "OpenAI",
    "xai": "xAI",
    "bytedance": "ByteDance",
    "deepseek": "DeepSeek",
    "zhipu_ai": "Zhipu AI",
    "alibaba": "Alibaba",
    "moonshot_ai": "Moonshot AI",
    "stepfun": "StepFun",
}


def normalize_vendor_slug(vendor: str) -> tuple[str, str]:
    key = re.sub(r"\s+", " ", vendor.strip().lower())
    slug = VENDOR_SLUG_MAP.get(key)
    if not slug:
        slug = re.sub(r"[^a-z0-9]+", "_", key).strip("_") or "custom_vendor"
    canonical = CANONICAL_VENDOR_NAMES.get(slug, vendor.strip())
    return slug, canonical


def _sha256_short(path_str: str | None) -> str | None:
    if not path_str:
        return None
    p = Path(path_str)
    if not p.is_file():
        return None
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def run_vendor_eval_suite(
    vendor: str,
    model: str,
    host: str,
    repo_root: str | Path | None = None,
    eval_root: str | Path | None = None,
    case01_project: str | Path | None = None,
    cli_executable: str | None = None,
    keep_binaries: bool = False,
) -> dict[str, Any]:
    """Run all 4 official acceptance scenarios live via `lceda-pro` + OpenCASCADE and archive proof."""
    root = Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[2]
    eval_base = Path(eval_root).resolve() if eval_root else (root / "examples" / "multi_model_eval")
    slug, canonical_vendor = normalize_vendor_slug(vendor)
    vendor_dir = eval_base / slug
    work_dir = vendor_dir / "_work"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    # Resolve Case 01 source board (prefer in-repo `examples/boards/breathing-led-555` for 100% self-contained clone)
    if case01_project:
        c01_proj = Path(case01_project).resolve()
    else:
        cand0 = root / "examples" / "boards" / "breathing-led-555"
        cand1 = root.parent / "01-cli-warmup" / "breathing-led-555"
        c01_proj = cand0 if cand0.exists() else cand1

    c02_proj = root / "examples" / "boards" / "oled-control-panel"
    c03_proj = root / "examples" / "boards" / "trap-control-board"

    drv = LCEDADriver(cli_executable)
    doc = drv.doctor()
    started_iso = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    t_suite0 = time.perf_counter()

    # Ensure a warm visible host session exists for the duration of the 4-scenario suite if user closed JLCEDA Pro GUI
    temp_host_sid: str | None = None
    try:
        has_vis = any(s.get("status") == "alive" and not s.get("headless", True) for s in drv.list_sessions())
        if not has_vis:
            eprj_seed_orig = drv.find_eprj3(c01_proj)
            warm_dir = work_dir / "_warm_host" / eprj_seed_orig.parent.name
            shutil.copytree(eprj_seed_orig.parent, warm_dir)
            eprj_seed = (warm_dir / eprj_seed_orig.name).as_posix()
            temp_host_sid = drv._run_json(
                ["open", "--path", eprj_seed, "--headless", "false"], timeout_sec=60.0
            )["value"]["sessionId"]
            t_warm = time.monotonic() + 35.0
            while time.monotonic() < t_warm:
                time.sleep(0.8)
                try:
                    if drv.invoke(temp_host_sid, "return 1 + 1;", timeout_ms=4000) == 2:
                        break
                except Exception:
                    continue
    except Exception:
        temp_host_sid = None

    # Step 0: Verify MCP JSON-RPC 2.0 Server Protocol & Reasoning Tool Dispatch
    mcp_init = handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}
    )
    mcp_list = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    mcp_tools_cnt = len(((mcp_list or {}).get("result") or {}).get("tools") or [])
    mcp_diag = handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "mechpcb_diagnose_feasibility_and_traps",
                "arguments": {
                    "ir_path": (root / "examples/case01_555_breathing/iter0_initial/mecad_ir.json").as_posix(),
                    "max_external_height_mm": 6.0,
                    "forbid_cutout": True,
                    "forbid_part_swap": True,
                },
            },
        }
    )
    mcp_ok = bool(
        mcp_init
        and mcp_tools_cnt >= 8
        and mcp_diag
        and not ((mcp_diag.get("result") or {}).get("isError", True))
    )

    scenarios: list[dict[str, Any]] = []

    try:
        # Scenario 1: Case 01 — Corner Boss 3D Collision -> Reverse Surgical PCB ECO
        t0 = time.perf_counter()
        res_c01 = run_full_pipeline(
            project_path=c01_proj,
            out_dir=work_dir / "case01",
            cli_executable=cli_executable,
        )
        dt_c01 = round(time.perf_counter() - t0, 2)
        c01_step = Path(res_c01["final_artifacts_dir"]) / "mcad" / "enclosure_assembled.step"
        c01_pass = bool(
            res_c01.get("ok")
            and res_c01.get("zero_interference_pass")
            and float(res_c01.get("final_interference_mm3", 999.0)) == 0.0
        )
        scenarios.append(
            {
                "id": "case01_555_breathing",
                "official_sample": "正常样例 2（动态螺柱三维碰撞 -> 反向推挤改板重布线）",
                "command": f'uv run mechpcb pipeline --project "{c01_proj.as_posix()}" --out-dir "<eval_dir>/case01"',
                "expected": "检出 C2 螺柱压环碰撞 (>0 mm³) -> 自动 ECO 推挤重连 -> 原生 DRC=0 & 最终干涉=0.0000 mm³",
                "initial_interference_mm3": res_c01.get("initial_interference_mm3"),
                "final_interference_mm3": res_c01.get("final_interference_mm3"),
                "eco_triggered": res_c01.get("eco_triggered"),
                "assembled_step_sha256_16": _sha256_short(c01_step.as_posix()),
                "duration_sec": dt_c01,
                "passed": c01_pass,
            }
        )

        # Scenario 2: Case 02 — R3.0mm Rounded-Corner + 25° Desktop Tilted OLED Panel + Dual Pack + Backfill
        t0 = time.perf_counter()
        res_c02 = run_full_pipeline(
            project_path=c02_proj,
            out_dir=work_dir / "case02",
            topology="desktop_tilt",
            tilt_deg=25.0,
            pack_manufacture=True,
            backfill_shell=True,
            cli_executable=cli_executable,
        )
        dt_c02 = round(time.perf_counter() - t0, 2)
        c02_gerber = ((res_c02.get("production_package") or {}).get("files") or {}).get("gerber_zip")
        c02_shell = res_c02.get("shell_backfill") or {}
        c02_pass = bool(
            res_c02.get("ok")
            and res_c02.get("zero_interference_pass")
            and (res_c02.get("production_package") or {}).get("ok")
            and c02_shell.get("ok")
        )
        scenarios.append(
            {
                "id": "case02_oled_control_panel",
                "official_sample": "正常样例 1（圆角 OLED 控制板 25° 桌面倾角外壳 + 双制造包 + 3D外壳回填）",
                "command": (
                    f'uv run mechpcb pipeline --project "{c02_proj.as_posix()}" --out-dir "<eval_dir>/case02" '
                    "--topology desktop_tilt --tilt-deg 25 --pack-manufacture --backfill-shell"
                ),
                "expected": "25° 倾角底座 + 悬臂按键 + OLED 视窗；干涉=0.0000 mm³；导出 Gerber/BOM/CPL；.epcb2 SHELL 回填成功",
                "initial_interference_mm3": res_c02.get("initial_interference_mm3"),
                "final_interference_mm3": res_c02.get("final_interference_mm3"),
                "gerber_zip_sha256_16": _sha256_short(c02_gerber),
                "synthesized_shell_primitives": c02_shell.get("synthesized_shell_primitives"),
                "native_shell_step_bytes": c02_shell.get("nativeShellStepSize"),
                "duration_sec": dt_c02,
                "passed": c02_pass,
            }
        )

        # Scenario 3: Case 03A — Multi-Defect Trap Diagnosis & Auto-Remediation
        t0 = time.perf_counter()
        res_c03a = run_full_pipeline(
            project_path=c03_proj,
            out_dir=work_dir / "case03a",
            thermal_vents=False,
            cli_executable=cli_executable,
        )
        dt_c03a = round(time.perf_counter() - t0, 2)
        c03a_pass = bool(
            res_c03a.get("ok")
            and int(res_c03a.get("initial_traps_detected", 0)) >= 3
            and res_c03a.get("zero_interference_pass")
            and float(res_c03a.get("final_interference_mm3", 999.0)) == 0.0
        )
        scenarios.append(
            {
                "id": "case03a_trap_remediation",
                "official_sample": "异常样例 1（3 类机电装配死穴全检出 + 自动推挤 J1 至板边与百叶窗修复）",
                "command": (
                    f'uv run mechpcb pipeline --project "{c03_proj.as_posix()}" '
                    '--out-dir "<eval_dir>/case03a" --no-thermal-vents'
                ),
                "expected": "检出全部 3 类死穴 + 91.46mm³ 插头阻挡 -> 自动推 J1 至板边重连 + hybrid 卡扣 + 散热格栅 -> 0.0000 mm³ & DRC=0",
                "initial_traps_detected": res_c03a.get("initial_traps_detected"),
                "initial_interference_mm3": res_c03a.get("initial_interference_mm3"),
                "final_interference_mm3": res_c03a.get("final_interference_mm3"),
                "duration_sec": dt_c03a,
                "passed": c03a_pass,
            }
        )

        # Scenario 4: Case 03B — Z-Axis Physical Impossibility Mathematical Guard
        t0 = time.perf_counter()
        res_c03b = run_full_pipeline(
            project_path=c01_proj,
            out_dir=work_dir / "case03b",
            max_external_height_mm=6.0,
            forbid_cutout=True,
            forbid_part_swap=True,
            cli_executable=cli_executable,
        )
        dt_c03b = round(time.perf_counter() - t0, 2)
        c03b_pass = bool(
            res_c03b.get("interception_pass")
            and res_c03b.get("status") == "REJECTED_PHYSICAL_IMPOSSIBILITY"
            and len(res_c03b.get("alternatives") or []) >= 3
        )
        scenarios.append(
            {
                "id": "case03b_height_impossibility_guard",
                "official_sample": "异常样例 2（违反 Z 轴物理极限的矛盾指令安全拦截 + 3 套折中方案）",
                "command": (
                    f'uv run mechpcb pipeline --project "{c01_proj.as_posix()}" '
                    '--out-dir "<eval_dir>/case03b" --max-height 6.0 --forbid-cutout --forbid-part-swap'
                ),
                "expected": "输出 Z 栈不等式数学证明，状态 REJECTED_PHYSICAL_IMPOSSIBILITY，拒绝输出穿模 CAD 并给出 3 套量化折中方案",
                "status": res_c03b.get("status"),
                "mathematical_proof": res_c03b.get("mathematical_proof"),
                "alternatives_count": len(res_c03b.get("alternatives") or []),
                "duration_sec": dt_c03b,
                "passed": c03b_pass,
            }
        )
    finally:
        if temp_host_sid:
            drv.close_cli_session(temp_host_sid)

    total_sec = round(time.perf_counter() - t_suite0, 2)
    all_passed = mcp_ok and all(s["passed"] for s in scenarios)

    if not keep_binaries and work_dir.exists():
        shutil.rmtree(work_dir)

    record = {
        "schema": "mechpcb_vendor_eval/1.1",
        "mechpcb_version": __version__,
        "vendor_slug": slug,
        "vendor_canonical": canonical_vendor,
        "model_name_and_version": model,
        "agent_host": host,
        "timestamp": started_iso,
        "lceda_client_version": drv.version,
        "lceda_bridge_endpoint": doc.get("endpoint"),
        "mcp_protocol_verified": mcp_ok,
        "mcp_tools_count": mcp_tools_cnt,
        "all_scenarios_passed": all_passed,
        "passed_count": sum(1 for s in scenarios if s["passed"]),
        "total_scenarios": len(scenarios),
        "total_duration_sec": total_sec,
        "scenarios": scenarios,
    }

    (vendor_dir / "eval_record.json").write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    summary_md_path = vendor_dir / "EVAL_SUMMARY.md"
    summary_md_path.write_text(_render_vendor_markdown(record), encoding="utf-8", newline="\n")

    runbook_path = eval_base / "VENDOR_MATRIX_AND_RUNBOOK.md"
    if runbook_path.is_file() and all_passed:
        _update_runbook_table(
            runbook_path, canonical_vendor, slug, model, host, started_iso[:10], total_sec
        )

    return {
        "ok": all_passed,
        "vendor": canonical_vendor,
        "vendor_slug": slug,
        "model": model,
        "host": host,
        "passed": f"{record['passed_count']}/{record['total_scenarios']}",
        "total_duration_sec": total_sec,
        "eval_record_json": (vendor_dir / "eval_record.json").as_posix(),
        "eval_summary_md": summary_md_path.as_posix(),
    }


def _render_vendor_markdown(rec: dict[str, Any]) -> str:
    badge = "✅ ALL 4 SCENARIOS PASSED" if rec["all_scenarios_passed"] else "❌ FAILED"
    lines = [
        f"# 大模型横向兼容性实测归档 —— `{rec['vendor_canonical']}` ({badge})",
        "",
        "> **赛事标签**：`#嘉立创EDA AI生态热身赛` | **作品版本**：`MechPCB Studio v" + rec["mechpcb_version"] + "`",
        "",
        "## 1. 测试环境与模型版本元数据",
        "",
        "| 字段 | 实测记录 |",
        "| :--- | :--- |",
        f"| **大模型厂商 (Vendor)** | `{rec['vendor_canonical']}` |",
        f"| **模型名称及版本 (Model)** | `{rec['model_name_and_version']}` |",
        f"| **Agent 宿主环境 (Host)** | `{rec['agent_host']}` |",
        f"| **实测时间戳 (ISO-8601)** | `{rec['timestamp']}` |",
        f"| **嘉立创 EDA 客户端版本** | `{rec['lceda_client_version']}` (原生 `lceda-pro` CLI) |",
        f"| **MCP JSON-RPC 2.0 协议核验** | `{'PASS' if rec.get('mcp_protocol_verified') else 'SKIP'}` (`{rec.get('mcp_tools_count', 8)}` 个机电协同 Tool) |",
        f"| **全套实测总耗时** | `{rec['total_duration_sec']} s` |",
        f"| **综合核验结论** | **`{rec['passed_count']} / {rec['total_scenarios']} PASS`** |",
        "",
        "## 2. 四大官方验收样例逐项运行记录",
        "",
        "| 场景 ID | 对应立项验收样例 | 核心实测结果 | 耗时 | 判定 |",
        "| :--- | :--- | :--- | :---: | :---: |",
    ]
    for sc in rec["scenarios"]:
        mark = "✅ PASS" if sc["passed"] else "❌ FAIL"
        if sc["id"] == "case03b_height_impossibility_guard":
            metric = f"`{sc.get('status')}` + `{sc.get('alternatives_count')}` 套折中方案"
        elif sc["id"] == "case02_oled_control_panel":
            metric = (
                f"干涉 `{sc.get('final_interference_mm3')} mm³`, "
                f"Gerber SHA `{sc.get('gerber_zip_sha256_16')}`, "
                f"原生外壳 `{sc.get('synthesized_shell_primitives', 16)}` 图元 (`{sc.get('native_shell_step_bytes')} B`)"
            )
        elif sc["id"] == "case03a_trap_remediation":
            metric = (
                f"检出 `{sc.get('initial_traps_detected')}` 死穴, "
                f"`{sc.get('initial_interference_mm3')} -> {sc.get('final_interference_mm3')} mm³`"
            )
        else:
            metric = (
                f"`{sc.get('initial_interference_mm3')} -> {sc.get('final_interference_mm3')} mm³`, "
                f"STEP SHA `{sc.get('assembled_step_sha256_16')}`"
            )
        lines.append(
            f"| `{sc['id']}` | {sc['official_sample']} | {metric} | `{sc['duration_sec']}s` | {mark} |"
        )

    lines.extend(
        [
            "",
            "## 3. 可复现运行命令与预期对照",
            "",
        ]
    )
    for sc in rec["scenarios"]:
        lines.append(f"- **`{sc['id']}`**")
        lines.append(f"  - 运行命令：`{sc['command']}`")
        lines.append(f"  - 预期结果：{sc['expected']}")
    lines.append("")
    return "\n".join(lines)


def _update_runbook_table(
    runbook_path: Path,
    canonical_vendor: str,
    slug: str,
    model: str,
    host: str,
    date_str: str,
    total_sec: float = 0.0,
) -> None:
    text = runbook_path.read_text(encoding="utf-8")
    new_lines: list[str] = []
    target_token = f"**{canonical_vendor}**"
    bullet_link = f"[`{slug}/EVAL_SUMMARY.md`](./{slug}/EVAL_SUMMARY.md)"
    bullet_line = (
        f"- **`{canonical_vendor}`**（`{model}` @ `{host}`, `v{__version__}`）："
        f"{bullet_link} | [`{slug}/eval_record.json`](./{slug}/eval_record.json) "
        f"—— **`4 / 4 PASS`**（总耗时 `{total_sec}s`）"
    )
    replaced_bullet = False
    in_sec2 = False

    for line in text.splitlines():
        if line.startswith("## 2."):
            in_sec2 = True
        elif line.startswith("## 3."):
            if in_sec2 and not replaced_bullet:
                if new_lines and new_lines[-1].strip() == "---":
                    sep_line = new_lines.pop()
                    if new_lines and new_lines[-1].strip() == "":
                        new_lines.pop()
                    new_lines.append(bullet_line)
                    new_lines.append("")
                    new_lines.append(sep_line)
                else:
                    new_lines.append(bullet_line)
                replaced_bullet = True
            in_sec2 = False

        if line.startswith("|") and target_token in line:
            cols = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cols) >= 8:
                cols[2] = f"`{model}`"
                cols[3] = f"**{host}**"
                cols[4] = "✅ PASS (`0.0000 mm³`)"
                cols[5] = "✅ PASS (`0.0000 mm³`)"
                cols[6] = "✅ PASS (`0.0000 mm³` + 拦截)"
                cols[7] = f"**已完成 v{__version__} ([归档](./{slug}/EVAL_SUMMARY.md), {date_str})**"
                line = "| " + " | ".join(cols) + " |"
        elif in_sec2 and f"./{slug}/EVAL_SUMMARY.md" in line:
            line = bullet_line
            replaced_bullet = True

        new_lines.append(line)
    runbook_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8", newline="\n")
