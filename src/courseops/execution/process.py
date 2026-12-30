"""Run one child process with a filtered environment, a timeout and bounded output.

This is process management, not a sandbox. It runs trusted instructor code only.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

MAX_OUTPUT_BYTES = 1024 * 1024

# Variables a Python child needs to start and find its tools on each platform.
_INHERITED = (
    "PATH",
    "PATHEXT",
    "HOME",
    "USERPROFILE",
    "HOMEDRIVE",
    "HOMEPATH",
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "WINDIR",
    "COMSPEC",
    "TEMP",
    "TMP",
    "TMPDIR",
    "APPDATA",
    "LOCALAPPDATA",
    "PROGRAMDATA",
    "LANG",
    "LANGUAGE",
    "TZ",
    "VIRTUAL_ENV",
    "UV_CACHE_DIR",
)
_FIXED = {
    "PYTHONIOENCODING": "utf-8",
    "PYTHONUTF8": "1",
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONNOUSERSITE": "1",
}


class LaunchError(Exception):
    """The program could not be started at all, for example because it is missing."""


@dataclass(frozen=True)
class ProcessResult:
    returncode: int | None  # None when the process was killed for timing out
    stdout: str
    stderr: str
    timed_out: bool
    duration: float
    truncated: bool = False  # output went past the limit and was cut


def child_environment(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return a small environment: what a child needs, never the whole parent's."""
    env = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in _INHERITED or key.upper().startswith("LC_")
    }
    env.update(_FIXED)
    if extra:
        env.update(extra)
    return env


def _read(handle, limit: int) -> tuple[str, bool]:
    handle.seek(0)
    data = handle.read(limit + 1)
    truncated = len(data) > limit
    text = data[:limit].decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n"), truncated


def _kill_tree(process: subprocess.Popen[bytes]) -> None:
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            capture_output=True,
            check=False,
        )
    else:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
    process.kill()


def run_process(
    argv: Sequence[str],
    *,
    cwd: Path,
    timeout: float,
    stdin: str | None = None,
    env: Mapping[str, str] | None = None,
    limit: int = MAX_OUTPUT_BYTES,
) -> ProcessResult:
    """Run ``argv`` without a shell and wait for it, at most ``timeout`` seconds.

    Output goes to temporary files, so memory stays bounded, and only the first
    ``limit`` bytes of each stream are kept. On timeout the whole process group
    is killed where the platform allows it. Raises :class:`LaunchError` when the
    program cannot start.
    """
    options: dict = {}
    if sys.platform == "win32":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    started = time.perf_counter()
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            process = subprocess.Popen(
                list(argv),
                cwd=cwd,
                env=dict(env) if env is not None else child_environment(),
                stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                **options,
            )
        except OSError as error:
            raise LaunchError(f"cannot start {argv[0]}: {error.strerror or error}") from None
        timed_out = False
        try:
            process.communicate(
                stdin.encode("utf-8") if stdin is not None else None, timeout=timeout
            )
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(process)
            process.wait()
        duration = time.perf_counter() - started
        stdout, cut_out = _read(out, limit)
        stderr, cut_err = _read(err, limit)
    return ProcessResult(
        returncode=None if timed_out else process.returncode,
        stdout=stdout,
        stderr=stderr,
        timed_out=timed_out,
        duration=duration,
        truncated=cut_out or cut_err,
    )
