"""The pytest plugin behind the ``candidate`` fixture.

``course test`` copies this file into each case's folder and loads it with
``-p course_candidate`` in the course's own Python, so the course environment
needs pytest but not this package. It reads the candidate from the
``COURSE_CANDIDATE`` environment variable and imports nothing from ``course``.
"""

from __future__ import annotations

import importlib
import importlib.util
import itertools
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

_counter = itertools.count(1)


@dataclass(frozen=True)
class RunResult:
    """What running the candidate printed and how it exited."""

    returncode: int
    stdout: str
    stderr: str


class Candidate:
    """The solution under test: a single file or a folder such as a package."""

    def __init__(self, info: dict) -> None:
        self.path = Path(info["path"])
        self.kind = info["kind"]  # "file" or "folder"
        self.name = info["name"]  # the solution's path in module.yaml
        self.timeout = float(info.get("timeout", 30))

    def load(self, name: str | None = None):
        """Import the candidate and return the module.

        A file candidate is imported fresh on every call. A folder candidate
        needs the name of a module or package inside it, such as ``"app"``.
        """
        if self.kind == "file":
            if name is not None:
                return importlib.import_module(name)
            unique = f"candidate_{next(_counter)}"
            spec = importlib.util.spec_from_file_location(unique, self.path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[unique] = module
            spec.loader.exec_module(module)
            return module
        if name is None:
            raise ValueError(
                "this candidate is a folder: name a module in it, such as candidate.load('app')"
            )
        return importlib.import_module(name)

    def run(
        self,
        file: str | None = None,
        *,
        stdin: str | None = None,
        args: tuple[str, ...] | list[str] = (),
        timeout: float | None = None,
    ) -> RunResult:
        """Run the candidate as a program. A folder candidate runs ``file``, default main.py."""
        if self.kind == "file":
            script, cwd = self.path, self.path.parent
        else:
            script, cwd = self.path / (file or "main.py"), self.path
        completed = subprocess.run(
            [sys.executable, str(script), *args],
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=cwd,
            timeout=timeout or self.timeout,
            check=False,
        )
        return RunResult(
            completed.returncode,
            completed.stdout.replace("\r\n", "\n"),
            completed.stderr.replace("\r\n", "\n"),
        )


def _info() -> dict | None:
    raw = os.environ.get("COURSE_CANDIDATE")
    return json.loads(raw) if raw else None


def pytest_configure(config) -> None:
    info = _info()
    if info is not None:
        folder = info["path"] if info["kind"] == "folder" else str(Path(info["path"]).parent)
        sys.path.insert(0, folder)


@pytest.fixture
def candidate() -> Candidate:
    """The reference solution being assessed."""
    info = _info()
    if info is None:
        pytest.fail("no candidate: these tests run under 'course test'")
    return Candidate(info)
