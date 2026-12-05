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
from typing import Any, Iterator

DEFAULT_WIN_CANDIDATES = [
    "D:/LCEDA/Professional/lceda-pro.exe",
    "C:/Program Files/lceda-pro/lceda-pro.exe",
]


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
        help_text = self._run_raw(["--help"], timeout_sec=25.0)
        m = re.search(r"(\d+\.\d+\.\d+(?:\.[0-9a-fA-F]+)?)", help_text)
        if not m:
            raise LCEDAError(f"Unable to parse client version from `--help`: {help_text[:200]}")
        ver = m.group(1)
        parts = [int(x) for x in ver.split(".")[:3]]
        if tuple(parts) < (4, 1, 70):
            raise LCEDAError(f"JLCEDA Pro v4.1.70+ required for official CLI, found {ver}")
        return ver

    def doctor(self) -> dict[str, Any]:
        return self._run_json(["doctor"], timeout_sec=20.0)["value"]

    def list_sessions(self) -> list[dict[str, Any]]:
        return self._run_json(["session", "list"], timeout_sec=20.0)["value"]

    @staticmethod
    def find_eprj3(project_path: str | Path) -> Path:
        p = Path(project_path).resolve()
        if p.is_file() and p.suffix.lower() == ".eprj3":
            return p
        if p.is_dir():
            hits = sorted(p.glob("*.eprj3"))
            if not hits:
                raise LCEDAError(f"No .eprj3 file found in directory: {p.as_posix()}")
            return hits[0]
        raise LCEDAError(f"Invalid project path: {p}")

    @contextmanager
    def open_session(self, project_path: str | Path, headless: bool = True) -> Iterator[SessionHandle]:
        eprj3 = self.find_eprj3(project_path).as_posix()
        if any(ord(ch) > 127 or ch == " " for ch in eprj3):
            raise LCEDAError(
                f"Pure ASCII space-free path required for .eprj3 stability, got: {eprj3}"
            )
        resp = self._run_json(
            ["open", "--path", eprj3, "--headless", "true" if headless else "false"],
            timeout_sec=60.0,
        )["value"]
        session_id = resp["sessionId"]
        handle = SessionHandle(
            driver=self,
            session_id=session_id,
            path=eprj3,
            headless=headless,
        )
        try:
            yield handle
        finally:
            self.close_cli_session(session_id)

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
