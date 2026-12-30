"""Walk course content without following links or entering generated folders."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

from ..discovery.paths import is_within

SKIPPED_DIRS = {"__pycache__", "node_modules", "dist", "venv"}


def content_files(base: Path, root: Path, suffix: str) -> Iterator[Path]:
    """Yield files under ``base`` ending in ``suffix``, sorted, staying inside ``root``.

    Hidden files and folders, caches, virtual environments and build output
    are not course content. Symbolic links that leave the course are skipped.
    """
    for directory, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIPPED_DIRS)
        for name in sorted(files):
            path = Path(directory) / name
            if name.endswith(suffix) and not name.startswith(".") and is_within(path, root):
                yield path
