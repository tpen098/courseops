"""Run the installed command in a subprocess, as users and CI do."""

import json
import subprocess
import sys
from pathlib import Path

COURSES = Path(__file__).parent / "fixtures" / "courses"


def run(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "courseops", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        cwd=cwd,
    )


def run_json(*args: str, cwd: Path | None = None) -> tuple[int, dict]:
    result = run(*args, "--format", "json", cwd=cwd)
    return result.returncode, json.loads(result.stdout)
