"""Official native JLCEDA Pro (`lceda-pro.exe` v4.1.70+) CLI driver.

Strictly wraps the official desktop CLI binary. Never touches `origin == "user"`
sessions, and never invokes legacy browser extensions or third-party daemons.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any, Iterator

DEFAULT_WIN_CANDIDATES = [
    "D:/LCEDA/Professional/lceda-pro.exe",
    "C:/Program Files/lceda-pro/lceda-pro.exe",
]

_VERSION_CACHE: dict[str, str] = {}


class LCEDAError(RuntimeError):
    """Raised when an official `lceda-pro` CLI command fails or violates version gates."""


@dataclass
class SessionHandle:
    driver: LCEDADriver
    session_id: str
    path: str
    headless: bool

    def invoke(self, code: str, args: dict[str, Any] | None = None, timeout_ms: int = 120000) -> Any:
        return self.driver.invoke(
            session_id=self.session_id,
            code=code,
            args=args,
            timeout_ms=timeout_ms,
        )

    def wait_and_open_pcb(self, target_pcb_uuid: str | None = None, max_wait_sec: float = 65.0) -> str:
        """Poll from Python (avoiding headless JS setTimeout throttling in v4.1.126+)
        until project info / PCB UUID is loaded, then open the PCB document and return its UUID.
        """
        deadline = time.monotonic() + max_wait_sec
        pcb_uuid: str | None = None
        while time.monotonic() < deadline and not pcb_uuid:
            time.sleep(0.7)
            try:
                info = self.invoke(
                    r"""
const want = (__CLI__.args && __CLI__.args.targetUuid) || null;
let uuid = null;
try {
  const ps = await eda.dmt_Pcb.getAllPcbsInfo();
  if (Array.isArray(ps) && ps.length) {
    const hit = want ? ps.find((p) => p && p.uuid === want) : null;
    uuid = (hit && hit.uuid) || (ps[0] && ps[0].uuid) || null;
  }
} catch (e) {}
if (!uuid) {
  try {
    const cp = await eda.dmt_Project.getCurrentProjectInfo();
    if (cp && Array.isArray(cp.data)) {
      for (const b of cp.data) {
        if (b && b.pcb && b.pcb.uuid) {
          if (!want || b.pcb.uuid === want) { uuid = b.pcb.uuid; break; }
          if (!uuid) uuid = b.pcb.uuid;
        }
      }
    }
  } catch (e) {}
}
return { pcbUuid: uuid };
""",
                    args={"targetUuid": target_pcb_uuid},
                    timeout_ms=10000,
                )
                if isinstance(info, dict) and info.get("pcbUuid"):
                    pcb_uuid = str(info["pcbUuid"])
            except Exception:
                continue
        if not pcb_uuid:
            raise LCEDAError(f"Timed out waiting for PCB UUID in session {self.session_id}")
        self.invoke(
            "await eda.dmt_EditorControl.openDocument(__CLI__.args.pcbUuid); return { ok: true };",
            args={"pcbUuid": pcb_uuid},
            timeout_ms=20000,
        )
        # Poll from Python until the active PCB canvas store is hydrated (`pcb_PrimitiveComponent.getAll()` returns Array)
        ready_deadline = time.monotonic() + 20.0
        attempt = 0
        while time.monotonic() < ready_deadline:
            time.sleep(0.35)
            attempt += 1
            try:
                cnt = self.invoke(
                    "const cs = await eda.pcb_PrimitiveComponent.getAll(); return Array.isArray(cs) ? cs.length : -1;",
                    timeout_ms=8000,
                )
                if isinstance(cnt, int) and cnt >= 0:
                    break
            except Exception:
                if attempt in (5, 12):
                    try:
                        self.invoke(
                            "await eda.dmt_EditorControl.openDocument(__CLI__.args.pcbUuid); return true;",
                            args={"pcbUuid": pcb_uuid},
                            timeout_ms=15000,
                        )
                    except Exception:
                        pass
        return pcb_uuid


class LCEDADriver:
    """Deterministic Python wrapper around the official `lceda-pro` CLI."""

    def __init__(self, executable: str | None = None) -> None:
        self.executable = self._resolve_executable(executable)
        self.version = self._probe_version()

    @staticmethod
    def _resolve_executable(explicit: str | None) -> str:
        candidates: list[str] = []
        if explicit:
            candidates.append(explicit)
        env_cli = os.environ.get("LCEDA_PRO_CLI") or os.environ.get("EASYEDA_PRO_CLI")
        if env_cli:
            candidates.append(env_cli)
        which_hit = shutil.which("lceda-pro") or shutil.which("easyeda-pro")
        if which_hit:
            candidates.append(which_hit)
        candidates.extend(DEFAULT_WIN_CANDIDATES)

        for cand in candidates:
            p = Path(cand)
            if p.is_file():
                norm = p.resolve().as_posix()
                if "Program Files (x86)" in norm:
                    continue
                return norm
        raise LCEDAError(
            "Could not locate official `lceda-pro` (v4.1.70+) executable. "
            "Set LCEDA_PRO_CLI or ensure lceda-pro is on PATH."
        )

    def _run_raw(self, cli_args: list[str], timeout_sec: float = 150.0) -> str:
        proc = subprocess.run(
            [self.executable, *cli_args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
        )
        out = (proc.stdout or "").strip()
        if not out and proc.stderr:
            out = proc.stderr.strip()
        return out

    def _run_json(self, cli_args: list[str], timeout_sec: float = 150.0) -> dict[str, Any]:
        raw = self._run_raw(cli_args, timeout_sec=timeout_sec)
        if not raw:
            raise LCEDAError(f"Empty CLI response from `{self.executable} {' '.join(cli_args)}`")
        # Extract the JSON object line if diagnostic lines precede it
        json_text = raw
        if not json_text.startswith("{"):
            idx = json_text.find("{")
            if idx >= 0:
                json_text = json_text[idx:]
        try:
            payload = json.loads(json_text)
        except json.JSONDecodeError as exc:
            raise LCEDAError(f"Non-JSON response from lceda-pro ({cli_args}): {raw[:400]}") from exc

        if not payload.get("ok", False):
            err = payload.get("error") or {}
            raise LCEDAError(
                f"lceda-pro {cli_args[0]} failed [{err.get('code', 'UNKNOWN')}]: {err.get('message', payload)}"
            )
        return payload

    def _probe_version(self) -> str:
        cached = _VERSION_CACHE.get(self.executable)
        if cached:
            return cached
        ver = ""
        try:
            doc_val = self._run_json(["doctor"], timeout_sec=15.0).get("value") or {}
            bv = str(doc_val.get("bridgeVersion") or "")
            m_doc = re.search(r"(\d+\.\d+\.\d+(?:\.[0-9a-fA-F]+)?)", bv)
            if m_doc:
                ver = m_doc.group(1)
        except Exception:
            ver = ""
        if not ver:
            help_text = self._run_raw(["--help"], timeout_sec=40.0)
            m = re.search(r"(\d+\.\d+\.\d+(?:\.[0-9a-fA-F]+)?)", help_text)
            if not m:
                raise LCEDAError(f"Unable to parse client version from `doctor`/`--help`: {help_text[:200]}")
            ver = m.group(1)
        parts = [int(x) for x in ver.split(".")[:3]]
        if tuple(parts) < (4, 1, 70):
            raise LCEDAError(f"JLCEDA Pro v4.1.70+ required for official CLI, found {ver}")
        _VERSION_CACHE[self.executable] = ver
        return ver

    def doctor(self) -> dict[str, Any]:
        return self._run_json(["doctor"], timeout_sec=20.0)["value"]

    def list_sessions(self) -> list[dict[str, Any]]:
        return self._run_json(["session", "list"], timeout_sec=20.0)["value"]

    @staticmethod
    def find_eprj3(project_path: str | Path) -> Path:
        from mechpcb.epro2_importer import resolve_project_to_ascii_eprj3

        try:
            return resolve_project_to_ascii_eprj3(project_path)
        except Exception as exc:
            raise LCEDAError(str(exc)) from exc

    @contextmanager
    def open_session(self, project_path: str | Path, headless: bool = True) -> Iterator[SessionHandle]:
        orig_eprj3_path = self.find_eprj3(project_path).resolve()
        eprj3 = orig_eprj3_path.as_posix()
        if any(ord(ch) > 127 or ch == " " for ch in eprj3):
            raise LCEDAError(
                f"Pure ASCII space-free path required for .eprj3 stability, got: {eprj3}"
            )
        effective_headless = headless
        cold_promoted = False
        temp_mirror_root: Path | None = None
        locked_by_user = False
        try:
            sessions = self.list_sessions()
            alive_visible = any(
                s.get("status") == "alive" and not s.get("headless", True)
                for s in sessions
            )
            for s in sessions:
                if s.get("status") == "alive" and s.get("path"):
                    try:
                        if Path(str(s["path"])).resolve() == orig_eprj3_path:
                            if s.get("origin") == "user":
                                locked_by_user = True
                            # Avoid JLCEDA Pro v4.1.126 duplicate-open document lock (`null.map` in get3DFile)
                            temp_mirror_root = Path(tempfile.mkdtemp(prefix="mechpcb_iso_"))
                            mirror_proj_dir = temp_mirror_root / orig_eprj3_path.parent.name
                            shutil.copytree(orig_eprj3_path.parent, mirror_proj_dir)
                            eprj3 = (mirror_proj_dir / orig_eprj3_path.name).as_posix()
                            break
                    except Exception:
                        continue
            if headless and not alive_visible:
                # JLCEDA Pro v4.1.126+ throttles standalone offscreen renderers when no visible
                # window is active; auto-promote temporary CLI session so IPC runs at full speed.
                effective_headless = False
                cold_promoted = True
        except Exception:
            if headless:
                effective_headless = False
                cold_promoted = True

        resp = self._run_json(
            ["open", "--path", eprj3, "--headless", "true" if effective_headless else "false"],
            timeout_sec=60.0,
        )["value"]
        session_id = resp["sessionId"]
        if cold_promoted or not effective_headless:
            t_warm = time.monotonic() + 30.0
            while time.monotonic() < t_warm:
                time.sleep(0.8)
                try:
                    if self.invoke(session_id, "return 1 + 1;", timeout_ms=4000) == 2:
                        break
                except Exception:
                    continue
        handle = SessionHandle(
            driver=self,
            session_id=session_id,
            path=eprj3,
            headless=effective_headless,
        )
        try:
            yield handle
        finally:
            self.close_cli_session(session_id)
            if temp_mirror_root is not None:
                # If caller modified `.epcb2` inside a CLI-owned working copy (never overwrite user-open board), sync back
                if not locked_by_user:
                    try:
                        mirror_pcb_dir = Path(eprj3).parent / "pcb"
                        orig_pcb_dir = orig_eprj3_path.parent / "pcb"
                        if mirror_pcb_dir.is_dir() and orig_pcb_dir.is_dir():
                            for mf in mirror_pcb_dir.glob("*.epcb2"):
                                shutil.copy2(mf, orig_pcb_dir / mf.name)
                    except Exception:
                        pass
                shutil.rmtree(temp_mirror_root, ignore_errors=True)

    def close_cli_session(self, session_id: str) -> dict[str, Any] | None:
        # Safety check: never close a user-owned window
        try:
            sessions = self.list_sessions()
            for s in sessions:
                if s.get("sessionId") == session_id and s.get("origin") == "user":
                    return None
        except Exception:
            pass
        try:
            return self._run_json(
                ["session", "close", "--session", session_id, "--destroy"],
                timeout_sec=25.0,
            )["value"]
        except Exception:
            return None

    def invoke(
        self,
        session_id: str,
        code: str,
        args: dict[str, Any] | None = None,
        timeout_ms: int = 120000,
    ) -> Any:
        args_json = json.dumps(args or {}, ensure_ascii=False)
        if len(args_json) + len(code) > 8000:
            # Windows CreateProcess caps CLI length at ~32 KB; spill large JS/payloads via `--code-file`
            tmp_fd, tmp_path = tempfile.mkstemp(suffix=".js", prefix="mechpcb_invoke_")
            try:
                os.close(tmp_fd)
                wrapped = f"__CLI__.args = Object.assign({{}}, __CLI__.args || {{}}, {args_json});\n{code}\n"
                Path(tmp_path).write_text(wrapped, encoding="utf-8")
                resp = self._run_json(
                    [
                        "invoke",
                        "--session",
                        session_id,
                        "--ext-uuid",
                        "eda",
                        "--timeout",
                        str(timeout_ms),
                        "--args",
                        "{}",
                        "--code-file",
                        Path(tmp_path).as_posix(),
                    ],
                    timeout_sec=max(30.0, timeout_ms / 1000.0 + 15.0),
                )
                return resp.get("value")
            finally:
                try:
                    Path(tmp_path).unlink(missing_ok=True)
                except Exception:
                    pass

        resp = self._run_json(
            [
                "invoke",
                "--session",
                session_id,
                "--ext-uuid",
                "eda",
                "--timeout",
                str(timeout_ms),
                "--args",
                args_json,
                "--code",
                code,
            ],
            timeout_sec=max(30.0, timeout_ms / 1000.0 + 15.0),
        )
        return resp.get("value")
