"""One logical ``solutions/`` namespace, kept in a folder or in a ``solution.zip``.

Entries in a ZIP are relative to the logical ``solutions/`` folder, so the
archive entry ``rectangle_area.py`` is the manifest path
``solutions/rectangle_area.py``, and a folder solution is a directory prefix.
An archive is validated as a whole before anything is read from it. Staging
writes regular files only, under the destination, and never changes the input.
"""

from __future__ import annotations

import posixpath
import shutil
import stat
import zipfile
from dataclasses import dataclass
from pathlib import Path

SOLUTIONS_DIR = "solutions"
SOLUTION_ZIP = "solution.zip"
MAX_READ_BYTES = 1024 * 1024
_CHUNK = 64 * 1024
_WRAPPERS = {"solution", "solutions"}


class StorageError(Exception):
    """The solutions cannot be read or staged safely."""


@dataclass(frozen=True)
class ArchiveLimits:
    entries: int = 2000
    entry_bytes: int = 16 * 1024 * 1024
    total_bytes: int = 64 * 1024 * 1024
    ratio: int = 100  # uncompressed / compressed, for entries above ratio_from bytes
    ratio_from: int = 1024 * 1024


LIMITS = ArchiveLimits()


def _normalized(name: str) -> str | None:
    """Return the safe relative form of an entry name, or None if it is unsafe."""
    if not name or name.startswith("/") or "\\" in name or "\0" in name:
        return None
    if len(name) > 1 and name[1] == ":":
        return None
    parts = name.rstrip("/").split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    return "/".join(parts)


def _logical(manifest_path: str) -> str | None:
    prefix = SOLUTIONS_DIR + "/"
    if not manifest_path.startswith(prefix):
        return None
    return manifest_path[len(prefix) :].rstrip("/") or None


def inspect_archive(path: Path, limits: ArchiveLimits = LIMITS) -> list[str]:
    """Return every reason the archive is unsafe or not in the canonical layout."""
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
    except (OSError, zipfile.BadZipFile) as error:
        return [f"cannot be read as a ZIP archive: {error}"]
    problems: list[str] = []
    if len(infos) > limits.entries:
        problems.append(f"has {len(infos)} entries, more than {limits.entries}")
    seen: dict[str, str] = {}
    total = 0
    for info in infos:
        name = _normalized(info.filename)
        if name is None:
            problems.append(f"entry {info.filename!r} is absolute or leaves the archive")
            continue
        if stat.S_ISLNK(info.external_attr >> 16):
            problems.append(f"entry {name!r} is a symbolic link")
        if info.flag_bits & 0x1:
            problems.append(f"entry {name!r} is encrypted")
        folded = name.casefold()
        if folded in seen:
            problems.append(f"entry {name!r} appears more than once")
        seen[folded] = name
        if info.is_dir():
            continue
        total += info.file_size
        if info.file_size > limits.entry_bytes:
            problems.append(f"entry {name!r} expands to more than {limits.entry_bytes} bytes")
        elif info.file_size > limits.ratio_from and info.file_size > limits.ratio * max(
            info.compress_size, 1
        ):
            problems.append(f"entry {name!r} expands more than {limits.ratio} times")
    if total > limits.total_bytes:
        problems.append(f"expands to {total} bytes, more than {limits.total_bytes}")
    names = list(seen.values())
    tops = {name.split("/", 1)[0] for name in names}
    if len(tops) == 1 and tops <= _WRAPPERS and all("/" in n or n in tops for n in names):
        problems.append(
            f"keeps its files under an extra '{tops.pop()}/' folder; entries must be "
            "relative to the solutions folder, so move them to the top of the archive"
        )
    return problems


class ZipSolutions:
    """The logical ``solutions/`` namespace of a validated ``solution.zip``."""

    def __init__(self, path: Path, limits: ArchiveLimits = LIMITS) -> None:
        self.path = path
        self.limits = limits
        problems = inspect_archive(path, limits)
        if problems:
            raise StorageError(f"{path.name} {'; '.join(problems)}")
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
        self._files: dict[str, zipfile.ZipInfo] = {}
        self._dirs: set[str] = set()
        for info in infos:
            name = _normalized(info.filename) or ""
            if info.is_dir():
                self._dirs.add(name)
            else:
                self._files[name] = info
            parent = posixpath.dirname(name)
            while parent:
                self._dirs.add(parent)
                parent = posixpath.dirname(parent)

    def kind(self, manifest_path: str) -> str | None:
        """Return "file", "dir" or None for a manifest path such as ``solutions/a.py``."""
        name = _logical(manifest_path)
        if name is None:
            return None
        if name in self._files:
            return "file"
        return "dir" if name in self._dirs else None

    def _members(self, name: str) -> list[str]:
        return sorted(e for e in self._files if e == name or e.startswith(name + "/"))

    def python_files(self, manifest_path: str) -> list[str]:
        """Return manifest paths of ``.py`` files at or under ``manifest_path``."""
        name = _logical(manifest_path)
        if name is None:
            return []
        return [f"{SOLUTIONS_DIR}/{e}" for e in self._members(name) if e.endswith(".py")]

    def read(self, manifest_path: str) -> bytes:
        name = _logical(manifest_path)
        info = self._files.get(name or "")
        if info is None:
            raise StorageError(f"{manifest_path} is not in {self.path.name}")
        if info.file_size > MAX_READ_BYTES:
            raise StorageError(f"{manifest_path} is larger than {MAX_READ_BYTES} bytes")
        try:
            with zipfile.ZipFile(self.path) as archive, archive.open(info) as handle:
                return handle.read(MAX_READ_BYTES + 1)[:MAX_READ_BYTES]
        except (OSError, zipfile.BadZipFile, RuntimeError) as error:
            raise StorageError(f"cannot read {manifest_path}: {error}") from None

    def stage(self, manifest_path: str, destination: Path) -> Path:
        """Extract a solution file (to ``destination``) or folder (into it).

        Only regular files are written, never outside the destination, and no
        entry may produce more bytes than the archive declares for it.
        """
        name = _logical(manifest_path)
        found = self.kind(manifest_path)
        if name is None or found is None:
            raise StorageError(f"{manifest_path} is not in {self.path.name}")
        if found == "file":
            bound = destination.parent
            pairs = [(name, destination)]
        else:
            bound = destination
            pairs = [(m, destination / m[len(name) + 1 :]) for m in self._members(name)]
        bound.mkdir(parents=True, exist_ok=True)
        limit = bound.resolve()
        with zipfile.ZipFile(self.path) as archive:
            for member, target in pairs:
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.resolve().is_relative_to(limit):
                    raise StorageError(f"{member!r} would be written outside the staging folder")
                self._extract(archive, self._files[member], target)
        return destination

    def stage_all(self, destination: Path) -> Path:
        """Extract the whole logical ``solutions/`` folder into ``destination``."""
        destination.mkdir(parents=True, exist_ok=True)
        limit = destination.resolve()
        with zipfile.ZipFile(self.path) as archive:
            for member in sorted(self._files):
                target = destination / member
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.resolve().is_relative_to(limit):
                    raise StorageError(f"{member!r} would be written outside the staging folder")
                self._extract(archive, self._files[member], target)
        return destination

    def _extract(self, archive: zipfile.ZipFile, info: zipfile.ZipInfo, target: Path) -> None:
        written = 0
        try:
            with archive.open(info) as source, target.open("xb") as sink:
                while chunk := source.read(_CHUNK):
                    written += len(chunk)
                    if written > info.file_size or written > self.limits.entry_bytes:
                        raise StorageError(f"{info.filename!r} expands past its declared size")
                    sink.write(chunk)
        except StorageError:
            target.unlink(missing_ok=True)
            raise
        except (OSError, zipfile.BadZipFile, RuntimeError) as error:
            if not isinstance(error, FileExistsError):
                target.unlink(missing_ok=True)
            raise StorageError(f"cannot extract {info.filename!r}: {error}") from None


class DirectorySolutions:
    """The ``solutions/`` folder of a module."""

    def __init__(self, module_dir: Path) -> None:
        self.base = module_dir

    def kind(self, manifest_path: str) -> str | None:
        path = self.base / manifest_path.rstrip("/")
        if path.is_dir():
            return "dir"
        return "file" if path.is_file() else None

    def stage(self, manifest_path: str, destination: Path) -> Path:
        """Copy a solution file to ``destination``, or a folder's contents into it."""
        source = self.base / manifest_path.rstrip("/")
        if source.is_dir():
            shutil.copytree(
                source,
                destination,
                ignore=shutil.ignore_patterns("__pycache__", ".*"),
                dirs_exist_ok=True,
            )
        elif source.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        else:
            raise StorageError(f"{manifest_path} does not exist")
        return destination

    def stage_all(self, destination: Path) -> Path:
        """Copy the whole ``solutions/`` folder into ``destination``."""
        return self.stage(f"{SOLUTIONS_DIR}/", destination)


SolutionStore = ZipSolutions | DirectorySolutions


def storage_problems(module_dir: Path) -> list[str]:
    """Return why a module's solutions cannot be used, if they cannot."""
    has_dir = (module_dir / SOLUTIONS_DIR).is_dir()
    has_zip = (module_dir / SOLUTION_ZIP).is_file()
    if has_dir and has_zip:
        return [f"has both a {SOLUTIONS_DIR}/ folder and a {SOLUTION_ZIP}; keep only one"]
    if has_zip:
        return [
            f"{SOLUTION_ZIP} {problem}" for problem in inspect_archive(module_dir / SOLUTION_ZIP)
        ]
    return []


def open_solutions(module_dir: Path) -> SolutionStore:
    """Return the module's solutions store. Raises :class:`StorageError` if unusable."""
    problems = storage_problems(module_dir)
    if problems:
        raise StorageError("; ".join(problems))
    if (module_dir / SOLUTION_ZIP).is_file():
        return ZipSolutions(module_dir / SOLUTION_ZIP)
    return DirectorySolutions(module_dir)


def open_zip_solutions(module_dir: Path) -> ZipSolutions | None:
    """Return the module's ZIP solutions when that is how it stores them.

    Raises :class:`StorageError` when the storage is unusable.
    """
    store = open_solutions(module_dir)
    return store if isinstance(store, ZipSolutions) else None
