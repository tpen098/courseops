"""Render built decks in a browser and measure layout problems.

The measuring runs in ``visual.mjs`` under the course's own Node, with the
Playwright that the slides folder installs. The browser may run course-owned
scripts, so the same trusted-author boundary as ``course test`` applies.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ...execution.process import LaunchError, run_process
from .build import DEFAULT_TIMEOUT, SlidevMissing, _environment, _tail

SCRIPT = Path(__file__).with_name("visual.mjs")
VIEWPORT = (980, 552)  # Slidev's default canvas


@dataclass
class SlideReport:
    number: int
    overflow: list[str] = field(default_factory=list)
    missing_images: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    screenshot: str | None = None


@dataclass
class VisualReport:
    slides: list[SlideReport]
    failure: str | None = None  # the check could not finish


def _slide(entry: dict[str, Any]) -> SlideReport:
    return SlideReport(
        number=int(entry["number"]),
        overflow=[str(x) for x in entry.get("overflow", [])],
        missing_images=[str(x) for x in entry.get("missing_images", [])],
        errors=[str(x) for x in entry.get("errors", [])],
        screenshot=entry.get("screenshot"),
    )


def visual_check(
    directory: Path, site: Path, shots: Path, timeout: float = DEFAULT_TIMEOUT
) -> VisualReport:
    """Measure every slide of the built ``site``. Raises :class:`SlidevMissing` for tooling."""
    node = shutil.which("node")
    if node is None:
        raise SlidevMissing("Node.js is not installed, so slides cannot be rendered")
    shutil.rmtree(shots, ignore_errors=True)
    argv = [node, str(SCRIPT), str(site), str(shots), *map(str, VIEWPORT)]
    try:
        result = run_process(argv, cwd=directory, timeout=timeout, env=_environment())
    except LaunchError as error:
        raise SlidevMissing(str(error)) from None
    if result.returncode == 3:
        raise SlidevMissing(_tail(result.stderr) or "the browser is not available")
    if result.timed_out:
        return VisualReport([], f"timed out after {timeout:g} seconds")
    try:
        document = json.loads(result.stdout.strip().splitlines()[-1])
        slides = [_slide(entry) for entry in document.get("slides", [])]
    except (ValueError, IndexError, KeyError, TypeError):
        output = _tail(result.stderr) or _tail(result.stdout) or "no output"
        return VisualReport([], f"the browser check failed: {output}")
    return VisualReport(slides, document.get("failure"))
