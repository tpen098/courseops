"""Write the ZIP solution archives used by the fixture courses.

The archives are committed. This script is their single source of truth:
edit ARCHIVES, then run

    uv run python tests/fixtures/build_archives.py

``tests/test_fixtures.py`` checks that every committed archive still has
exactly the entries listed here.
"""

from __future__ import annotations

import sys
import warnings
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
COURSES = HERE / "courses"
DATE = (1980, 1, 1, 0, 0, 0)
FILE_MODE = 0o100644 << 16
SYMLINK_MODE = 0o120777 << 16

RECTANGLE = b'''def rectangle_area(width, height):
    """Return the area of a rectangle."""
    return width * height
'''

RECTANGLE_V2 = b'''from helpers.shapes import area


def rectangle_area(width, height):
    """Return the area of a rectangle using a helper module."""
    return area(width, height)
'''

SHAPES = b"""def area(width, height):
    return width * height
"""

# Each entry is (name, data, kind) where kind is "file" or "symlink".
ARCHIVES: dict[str, list[tuple[str, bytes, str]]] = {
    # Canonical layout: entries are relative to the logical solutions directory.
    "zip-solutions/modules/introduction/solution.zip": [
        ("rectangle_area.py", RECTANGLE, "file"),
        ("rectangle_area_v2.py", RECTANGLE_V2, "file"),
        ("helpers/shapes.py", SHAPES, "file"),
    ],
    # Non-canonical layout with an extra solution/ wrapper folder.
    "solution-storage/modules/wrapped/solution.zip": [
        ("solution/rectangle_area.py", RECTANGLE, "file"),
    ],
    # Has a solutions/ directory as well: both storage formats at once.
    "solution-storage/modules/both/solution.zip": [
        ("rectangle_area.py", RECTANGLE, "file"),
    ],
    "unsafe-archives/modules/traversal/solution.zip": [
        ("rectangle_area.py", RECTANGLE, "file"),
        ("../../escape.py", b"print('escaped')\n", "file"),
    ],
    "unsafe-archives/modules/absolute/solution.zip": [
        ("rectangle_area.py", RECTANGLE, "file"),
        ("/tmp/absolute.py", b"print('absolute')\n", "file"),
    ],
    "unsafe-archives/modules/duplicate/solution.zip": [
        ("rectangle_area.py", RECTANGLE, "file"),
        ("rectangle_area.py", b"def rectangle_area(width, height):\n    return 0\n", "file"),
    ],
    "unsafe-archives/modules/symlink/solution.zip": [
        ("rectangle_area.py", RECTANGLE, "file"),
        ("outside.py", b"../../../../etc/hosts", "symlink"),
    ],
    # 8 MiB of zeros compresses to a few kilobytes: an expansion-ratio case.
    "unsafe-archives/modules/expansion/solution.zip": [
        ("rectangle_area.py", RECTANGLE, "file"),
        ("padding.txt", b"\0" * (8 * 1024 * 1024), "file"),
    ],
}


def write_archive(path: Path, entries: list[tuple[str, bytes, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with (
        warnings.catch_warnings(),
        zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive,
    ):
        warnings.simplefilter("ignore", UserWarning)  # duplicate names are intended
        for name, data, kind in entries:
            info = zipfile.ZipInfo(name, date_time=DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3  # Unix, so the mode bits are meaningful
            info.external_attr = SYMLINK_MODE if kind == "symlink" else FILE_MODE
            archive.writestr(info, data)


def main() -> int:
    for relative, entries in ARCHIVES.items():
        write_archive(COURSES / relative, entries)
        print(relative)
    return 0


if __name__ == "__main__":
    sys.exit(main())
