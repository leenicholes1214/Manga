"""Managed isolated server harness for 漫港 MangaHK opaque-box E2E tests.

Uses only Python 3.12 stdlib. Never imports application internals (backend.*).
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Optional


DEFAULT_SECRET_KEY = "mangahk-e2e-isolated-secret-key"


class HarnessStartupError(RuntimeError):
    """Raised when the managed or external server fails to start or become healthy."""


@dataclass
class ServerHandle:
    """Runtime metadata for a managed or external MangaHK server instance."""

    base_url: str
    host: str
    port: int
    db_path: Optional[Path]
    media_dir: Optional[Path]
    tmp_dir: Optional[Path]
    managed: bool
    stdout_log: Optional[Path]
    stderr_log: Optional[Path]
    pid: Optional[int]


def find_free_port(host: str = "127.0.0.1") -> int:
    """Bind an ephemeral TCP port on `host` and return the available port number."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def get_active_base_url() -> str:
    """Return the active E2E target base URL from environment variables."""
    url = (
        os.environ.get("MANGAHK_E2E_ACTIVE_URL")
        or os.environ.get("MANGAHK_E2E_BASE_URL")
        or ""
    ).strip()
    if not url:
        raise RuntimeError(
            "No active E2E server URL found. Set MANGAHK_E2E_ACTIVE_URL or "
            "MANGAHK_E2E_BASE_URL, or run via `python3 -m tests.e2e.run_e2e`."
        )
    return url.rstrip("/")


def _read_tail(path: Optional[Path], max_chars: int = 4000) -> str:
    if path is None or not path.exists():
        return "<no log output>"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        if len(text) <= max_chars:
            return text or "<empty>"
        return "... [truncated] ...\n" + text[-max_chars:]
    except OSError as exc:
        return f"<unable to read log: {exc}>"


def _probe_health(base_url: str, timeout: float = 2.0) -> tuple[bool, str]:
    """Probe GET /api/health. Returns (is_healthy, detail)."""
    url = f"{base_url.rstrip('/')}/api/health"
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", resp.getcode())
            body = resp.read().decode("utf-8", errors="replace")
            if status != 200:
                return False, f"HTTP {status}: {body[:200]}"
            try:
                data = json.loads(body)
            except json.JSONDecodeError:
                return False, f"Non-JSON health response: {body[:200]}"
            if isinstance(data, dict) and str(data.get("status", "")).lower() == "ok":
                return True, body
            return False, f"Unexpected health payload: {body[:200]}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTPError {exc.code}: {exc.reason}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return False, str(exc)


class ManagedServer:
    """Context manager managing either an external or isolated subprocess MangaHK server."""

    def __init__(
        self,
        *,
        repo_root: Optional[Path] = None,
        base_url: Optional[str] = None,
        host: str = "127.0.0.1",
        port: Optional[int] = None,
        startup_timeout: float = 30.0,
        skip_seed: bool = False,
        keep_tmp: Optional[bool] = None,
        extra_env: Optional[dict[str, str]] = None,
        secret_key: str = DEFAULT_SECRET_KEY,
        seed_timeout: float = 60.0,
    ) -> None:
        self.repo_root = (
            Path(repo_root).resolve()
            if repo_root is not None
            else Path(__file__).resolve().parents[2]
        )
        env_base = os.environ.get("MANGAHK_E2E_BASE_URL", "").strip()
        resolved_base = (base_url or env_base).strip()
        self._external_base_url: Optional[str] = (
            resolved_base.rstrip("/") if resolved_base else None
        )
        self.host = host
        self.port = port
        self.startup_timeout = float(startup_timeout)
        self.skip_seed = bool(skip_seed)
        if keep_tmp is None:
            self.keep_tmp = os.environ.get("MANGAHK_E2E_KEEP_TMP", "").strip() in {
                "1",
                "true",
                "yes",
                "on",
            }
        else:
            self.keep_tmp = bool(keep_tmp)
        self.extra_env = dict(extra_env or {})
        self.secret_key = secret_key
        self.seed_timeout = float(seed_timeout)

        self._proc: Optional[subprocess.Popen[bytes]] = None
        self._stdout_fh: Optional[IO[bytes]] = None
        self._stderr_fh: Optional[IO[bytes]] = None
        self._tmp_dir: Optional[Path] = None
        self.handle: Optional[ServerHandle] = None

    def _poll_until_healthy(
        self,
        base_url: str,
        *,
        stdout_log: Optional[Path] = None,
        stderr_log: Optional[Path] = None,
    ) -> None:
        deadline = time.monotonic() + self.startup_timeout
        last_detail = "not polled yet"
        while time.monotonic() < deadline:
            if self._proc is not None:
                rc = self._proc.poll()
                if rc is not None:
                    self._flush_logs()
                    stderr_tail = _read_tail(stderr_log)
                    stdout_tail = _read_tail(stdout_log)
                    raise HarnessStartupError(
                        f"Managed server exited prematurely with code {rc}.\n"
                        f"--- stderr ---\n{stderr_tail}\n"
                        f"--- stdout ---\n{stdout_tail}"
                    )
            ok, detail = _probe_health(base_url, timeout=min(2.0, max(0.2, deadline - time.monotonic())))
            if ok:
                return
            last_detail = detail
            time.sleep(0.2)

        self._flush_logs()
        stderr_tail = _read_tail(stderr_log)
        stdout_tail = _read_tail(stdout_log)
        raise HarnessStartupError(
            f"Server at {base_url} did not become healthy within {self.startup_timeout:.1f}s. "
            f"Last health check error: {last_detail}\n"
            f"--- stderr ---\n{stderr_tail}\n"
            f"--- stdout ---\n{stdout_tail}"
        )

    def _flush_logs(self) -> None:
        for fh in (self._stdout_fh, self._stderr_fh):
            if fh is not None and not fh.closed:
                try:
                    fh.flush()
                except OSError:
                    pass

    def _build_env(self, port: int, db_path: Path, media_dir: Path) -> dict[str, str]:
        env = os.environ.copy()
        existing_py = env.get("PYTHONPATH", "")
        root_str = str(self.repo_root)
        env["PYTHONPATH"] = f"{root_str}{os.pathsep}{existing_py}" if existing_py else root_str
        env["PYTHONUNBUFFERED"] = "1"
        env["MANGAHK_HOST"] = self.host
        env["MANGAHK_PORT"] = str(port)
        env["MANGAHK_DB_PATH"] = str(db_path)
        env["MANGAHK_MEDIA_DIR"] = str(media_dir)
        env["MANGAHK_SECRET_KEY"] = self.secret_key
        env.update(self.extra_env)
        return env

    def _run_seed_if_present(self, env: dict[str, str]) -> None:
        if self.skip_seed:
            return
        seed_script = self.repo_root / "backend" / "scripts" / "generate_sample_manga.py"
        if not seed_script.is_file():
            return
        try:
            proc = subprocess.run(
                [sys.executable, str(seed_script)],
                cwd=str(self.repo_root),
                env=env,
                capture_output=True,
                text=True,
                timeout=self.seed_timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise HarnessStartupError(
                f"Seed script {seed_script} timed out after {self.seed_timeout:.1f}s."
            ) from exc
        if proc.returncode != 0:
            raise HarnessStartupError(
                f"Seed script {seed_script} failed with exit code {proc.returncode}.\n"
                f"--- stderr ---\n{proc.stderr[-3000:] if proc.stderr else '<empty>'}\n"
                f"--- stdout ---\n{proc.stdout[-2000:] if proc.stdout else '<empty>'}"
            )

    def start(self) -> ServerHandle:
        if self._external_base_url is not None:
            parsed_host = self.host
            parsed_port = self.port or 80
            try:
                from urllib.parse import urlparse

                parsed = urlparse(self._external_base_url)
                if parsed.hostname:
                    parsed_host = parsed.hostname
                if parsed.port:
                    parsed_port = parsed.port
                elif parsed.scheme == "https":
                    parsed_port = 443
            except Exception:
                pass
            self._poll_until_healthy(self._external_base_url)
            self.handle = ServerHandle(
                base_url=self._external_base_url,
                host=parsed_host,
                port=parsed_port,
                db_path=None,
                media_dir=None,
                tmp_dir=None,
                managed=False,
                stdout_log=None,
                stderr_log=None,
                pid=None,
            )
            return self.handle

        tmp_dir = Path(tempfile.mkdtemp(prefix="mangahk_e2e_"))
        self._tmp_dir = tmp_dir
        db_path = tmp_dir / "mangahk.db"
        media_dir = tmp_dir / "private_media"
        media_dir.mkdir(parents=True, exist_ok=True)
        stdout_log = tmp_dir / "server_stdout.log"
        stderr_log = tmp_dir / "server_stderr.log"

        port = self.port if self.port is not None else find_free_port(self.host)
        base_url = f"http://{self.host}:{port}"
        env = self._build_env(port, db_path, media_dir)

        try:
            self._run_seed_if_present(env)
            self._stdout_fh = stdout_log.open("wb")
            self._stderr_fh = stderr_log.open("wb")
            self._proc = subprocess.Popen(
                [sys.executable, "-m", "backend.app.server"],
                cwd=str(self.repo_root),
                env=env,
                stdout=self._stdout_fh,
                stderr=self._stderr_fh,
                start_new_session=True,
            )
            self._poll_until_healthy(
                base_url, stdout_log=stdout_log, stderr_log=stderr_log
            )
            self.handle = ServerHandle(
                base_url=base_url,
                host=self.host,
                port=port,
                db_path=db_path,
                media_dir=media_dir,
                tmp_dir=tmp_dir,
                managed=True,
                stdout_log=stdout_log,
                stderr_log=stderr_log,
                pid=self._proc.pid,
            )
            return self.handle
        except Exception:
            self.stop()
            raise

    def stop(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            except PermissionError:
                proc.terminate()
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    proc.kill()
                try:
                    proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    pass

        for fh_attr in ("_stdout_fh", "_stderr_fh"):
            fh = getattr(self, fh_attr, None)
            setattr(self, fh_attr, None)
            if fh is not None and not fh.closed:
                try:
                    fh.close()
                except OSError:
                    pass

        tmp_dir = self._tmp_dir
        self._tmp_dir = None
        if tmp_dir is not None and not self.keep_tmp:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def __enter__(self) -> ServerHandle:
        return self.start()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop()
