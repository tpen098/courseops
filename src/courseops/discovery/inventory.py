"""Find the course root and build the course inventory from its manifests."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ..config.loader import ConfigError, ConfigIssue, LoadedYaml
from ..config.manifest import CourseManifest, ModuleManifest
from ..config.types import SLUG_PATTERN
from ..config.validate import read_course_manifest, read_module_manifest
from .paths import is_within

ROOT_MANIFEST = "course.yaml"
MODULE_MANIFEST = "module.yaml"
MODULES_DIR = "modules"

_PREFIX = re.compile(r"^(\d+)[-_](.+)$")
_IGNORED_DIRS = {"__pycache__", "node_modules"}


class RootNotFoundError(LookupError):
    """No ``course.yaml`` in the start directory or any parent."""


def find_root(start: Path) -> Path:
    """Return the nearest directory at or above ``start`` holding ``course.yaml``."""
    start = start.resolve()
    for directory in (start, *start.parents):
        if (directory / ROOT_MANIFEST).is_file():
            return directory
    raise RootNotFoundError(f"no {ROOT_MANIFEST} found in {start} or any parent folder")


def split_prefix(name: str) -> tuple[int | None, str]:
    """Split ``01-introduction`` into ``(1, "introduction")``.

    A name without a numeric order prefix comes back unchanged with ``None``.
    """
    match = _PREFIX.match(name)
    if match:
        return int(match.group(1)), match.group(2)
    return None, name


@dataclass(frozen=True)
class ModuleDirectory:
    """A folder under ``modules/``."""

    name: str
    path: str  # root-relative, such as "modules/01-introduction"
    prefix: int | None
    id: str | None  # None when the name minus its prefix is not a valid ID
    escapes: bool = False  # a symlink that resolves outside the course


@dataclass(frozen=True)
class Module:
    """A declared module that resolved to exactly one folder."""

    id: str
    position: int
    directory: ModuleDirectory
    manifest: ModuleManifest | None
    issues: tuple[ConfigIssue, ...] = ()
    has_manifest: bool = True
    source: LoadedYaml | None = None

    @property
    def manifest_path(self) -> str:
        return f"{self.directory.path}/{MODULE_MANIFEST}"

    def line_for(self, *location: str | int) -> int | None:
        return self.source.line_for(location) if self.source else None

    @property
    def path(self) -> str:
        return self.directory.path


@dataclass(frozen=True)
class Course:
    """A loaded course: its root manifest, its module folders and its modules."""

    root: Path
    manifest: CourseManifest
    directories: tuple[ModuleDirectory, ...]
    modules: tuple[Module, ...]
    missing: tuple[str, ...] = ()  # declared IDs with no folder
    ambiguous: dict[str, tuple[ModuleDirectory, ...]] = field(default_factory=dict)
    source: LoadedYaml | None = None

    def line_for(self, *location: str | int) -> int | None:
        return self.source.line_for(location) if self.source else None

    def module(self, module_id: str) -> Module | None:
        return next((module for module in self.modules if module.id == module_id), None)

    @property
    def undeclared(self) -> tuple[ModuleDirectory, ...]:
        declared = set(self.manifest.modules)
        return tuple(d for d in self.directories if d.id not in declared)


def scan_module_directories(root: Path) -> tuple[ModuleDirectory, ...]:
    """List the folders under ``modules/``, skipping hidden and generated ones."""
    base = root / MODULES_DIR
    if not base.is_dir():
        return ()
    found = []
    for entry in sorted(base.iterdir(), key=lambda p: p.name):
        if not entry.is_dir() or entry.name.startswith(".") or entry.name in _IGNORED_DIRS:
            continue
        prefix, rest = split_prefix(entry.name)
        module_id = rest if SLUG_PATTERN.match(rest) else None
        found.append(
            ModuleDirectory(
                name=entry.name,
                path=f"{MODULES_DIR}/{entry.name}",
                prefix=prefix,
                id=module_id,
                escapes=not is_within(entry, root),
            )
        )
    return tuple(found)


def _load_module(root: Path, module_id: str, position: int, directory: ModuleDirectory) -> Module:
    manifest_path = root / directory.path / MODULE_MANIFEST
    display = f"{directory.path}/{MODULE_MANIFEST}"
    if directory.escapes or not manifest_path.is_file():
        return Module(module_id, position, directory, None, has_manifest=False)
    try:
        manifest, source = read_module_manifest(manifest_path, display)
    except ConfigError as error:
        return Module(module_id, position, directory, None, error.issues)
    return Module(module_id, position, directory, manifest, source=source)


def load_course(root: Path) -> Course:
    """Load ``course.yaml`` and every declared module under ``root``.

    Raises :class:`ConfigError` when the root manifest itself is invalid.
    Problems with individual modules are kept on the returned course so that
    one bad module does not hide the rest.
    """
    root = root.resolve()
    manifest, source = read_course_manifest(root / ROOT_MANIFEST)
    directories = scan_module_directories(root)
    by_id: dict[str, list[ModuleDirectory]] = {}
    for directory in directories:
        if directory.id is not None:
            by_id.setdefault(directory.id, []).append(directory)

    modules = []
    missing = []
    ambiguous = {}
    for position, module_id in enumerate(manifest.modules):
        candidates = by_id.get(module_id, [])
        if not candidates:
            missing.append(module_id)
        elif len(candidates) > 1:
            ambiguous[module_id] = tuple(candidates)
        else:
            modules.append(_load_module(root, module_id, position, candidates[0]))
    for module_id, candidates in by_id.items():
        if len(candidates) > 1 and module_id not in ambiguous:
            ambiguous[module_id] = tuple(candidates)

    return Course(root, manifest, directories, tuple(modules), tuple(missing), ambiguous, source)
