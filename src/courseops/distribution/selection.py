"""Choose the files students receive. Allowlist only: nothing is copied unless a rule here names it.

Rules, in order:

- the root ``README.md`` and each ``distribution.include_root`` path;
- each declared module's ``notes/``, ``exercises/`` and ``assets/`` folders,
  and its own ``requirements.txt``;
- an exercise's tests, only when the exercise sets ``public_tests`` and the
  course sets ``distribution.include_public_tests``;
- generated files: the course index, slide PDFs and, with
  ``distribution.solutions: zip``, one ``solution.zip`` per module.

Inside those, hidden files, caches, virtual environments, build output,
manifests, key files, solution and export archives and symbolic links are always left out.
"""

from __future__ import annotations

import fnmatch
import os
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from ..discovery.inventory import MODULE_MANIFEST, ROOT_MANIFEST, Course, Module
from ..discovery.paths import PathEscapeError, is_within, resolve_within, to_posix

STUDENT_FOLDERS = ("notes", "exercises", "assets")
MODULE_FILES = ("requirements.txt",)
README = "README.md"
INDEX = "CONTENTS.md"
PDF_FOLDER = "slides"

_SKIPPED_DIRS = {"__pycache__", "node_modules", "dist", "venv", "site-packages"}
_BANNED_FILES = (
    ROOT_MANIFEST,
    MODULE_MANIFEST,
    "*.pyc",
    "*.pyo",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa*",
    "id_ed25519*",
    "id_ecdsa*",
    "solution.zip",
    "*-student.zip",
    "*.log",
)
_BANNED_ROOTS = {"modules", "dist", "solutions", "tests"}


@dataclass(frozen=True)
class Entry:
    """One file in the student export."""

    path: str  # inside the export, with "/" separators
    reason: str  # which rule chose it, for previews
    source: Path | None = None  # file to copy, or None for generated content
    data: bytes | None = None  # generated content; PDFs are read from ``source``


@dataclass
class Selection:
    entries: list[Entry] = field(default_factory=list)
    left_out: list[tuple[str, str]] = field(default_factory=list)  # (path, why)
    refused: list[tuple[str, str]] = field(default_factory=list)  # configuration problems

    def add(self, entry: Entry) -> None:
        self.entries.append(entry)

    def sorted(self) -> list[Entry]:
        return sorted(self.entries, key=lambda e: e.path)


def banned_reason(name: str) -> str | None:
    """Return why a file name is never student material, or None."""
    if name.lower().startswith(".env"):
        return "environment file"
    if name.startswith("."):
        return "hidden file"
    for pattern in _BANNED_FILES:
        if fnmatch.fnmatch(name.lower(), pattern):
            return "manifest" if name.endswith(".yaml") else "never shipped"
    return None


def _walk(base: Path, root: Path, selection: Selection) -> Iterator[Path]:
    """Yield shippable files under ``base``, recording what is left out and why."""
    for directory, dirs, files in os.walk(base):
        here = Path(directory)
        kept = []
        for name in sorted(dirs):
            path = here / name
            if path.is_symlink():
                selection.left_out.append((to_posix(path, root), "symbolic link"))
            elif name.startswith(".") or name in _SKIPPED_DIRS:
                selection.left_out.append((to_posix(path, root) + "/", "generated or hidden"))
            else:
                kept.append(name)
        dirs[:] = kept
        for name in sorted(files):
            path = here / name
            shown = to_posix(path, root)
            why = "symbolic link" if path.is_symlink() else banned_reason(name)
            if why is None and not is_within(path, root):
                why = "outside the course"
            if why is not None:
                selection.left_out.append((shown, why))
                continue
            yield path


def _add_tree(base: Path, root: Path, reason: str, selection: Selection) -> None:
    if base.is_symlink():
        selection.left_out.append((to_posix(base, root), "symbolic link"))
        return
    if base.is_file():
        why = banned_reason(base.name)
        if why is None:
            selection.add(Entry(to_posix(base, root), reason, source=base))
        else:
            selection.left_out.append((to_posix(base, root), why))
        return
    for path in _walk(base, root, selection):
        selection.add(Entry(to_posix(path, root), reason, source=path))


def _root_files(course: Course, selection: Selection) -> None:
    root = course.root
    readme = root / README
    if readme.is_file() and not readme.is_symlink():
        selection.add(Entry(README, "course README", source=readme))
    else:
        selection.refused.append((README, "the course has no README.md for students"))
    presentations = course.manifest.presentations
    slides = presentations.directory.rstrip("/").split("/")[0] if presentations else None
    for item in course.manifest.distribution.include_root:
        top = item.rstrip("/").split("/")[0]
        if item.rstrip("/") == README:
            continue
        if top in _BANNED_ROOTS or top == slides or banned_reason(Path(item).name):
            selection.refused.append(
                (item, "include_root cannot name manifests, modules, slides, dist or private files")
            )
            continue
        try:
            path = resolve_within(root, item)
        except PathEscapeError:
            selection.refused.append((item, "resolves outside the course"))
            continue
        if not path.exists():
            selection.refused.append((item, "does not exist"))
            continue
        _add_tree(path, root, "root file", selection)


def _public_tests(course: Course, module: Module, selection: Selection) -> None:
    if not course.manifest.distribution.include_public_tests or module.manifest is None:
        return
    base = course.root / module.path
    for exercise in module.manifest.exercises:
        if not exercise.public_tests:
            continue
        for test in exercise.tests:
            try:
                path = resolve_within(base, test)
            except PathEscapeError:
                continue  # reported by course check
            if path.exists():
                _add_tree(path, course.root, f"public tests of {exercise.id}", selection)


def select_files(course: Course) -> Selection:
    """Return the copied files of the student export (generated files are added later)."""
    selection = Selection()
    _root_files(course, selection)
    for module in course.modules:
        if module.directory.escapes:
            continue
        base = course.root / module.path
        for folder in STUDENT_FOLDERS:
            path = base / folder
            if path.exists() or path.is_symlink():
                _add_tree(path, course.root, folder, selection)
        for name in MODULE_FILES:
            path = base / name
            if path.exists() or path.is_symlink():
                _add_tree(path, course.root, "module file", selection)
        _public_tests(course, module, selection)
    unique: dict[str, Entry] = {}
    for entry in selection.entries:
        unique.setdefault(entry.path, entry)
    selection.entries = list(unique.values())
    return selection
