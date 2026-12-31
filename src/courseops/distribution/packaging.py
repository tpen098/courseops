"""Generated student files and deterministic archives.

The same inputs always give the same bytes: entries are sorted, paths use
``/``, and every entry carries a fixed date and file mode.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import tempfile
import zipfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ..discovery.inventory import Course, Module
from ..storage.solutions import SOLUTIONS_DIR, StorageError, open_solutions
from .selection import INDEX, Entry, banned_reason

FIXED_DATE = (1980, 1, 1, 0, 0, 0)
MANIFEST_SCHEMA_VERSION = 1
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def zip_bytes(files: Iterable[tuple[str, bytes]]) -> bytes:
    """Return a ZIP of ``(name, data)`` pairs, sorted, with fixed metadata."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in sorted(files):
            info = zipfile.ZipInfo(name, date_time=FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 3  # Unix, so the mode means the same everywhere
            archive.writestr(info, data, compresslevel=9)
    return buffer.getvalue()


def solution_archive(course: Course, module: Module) -> bytes | None:
    """Build a module's student ``solution.zip`` from its declared solutions.

    Entries are relative to the solutions folder. Files in the solutions that
    no exercise declares ship too when they are not Python, such as the data a
    solution reads; undeclared Python files, such as drafts, stay out. Returns
    None when the module declares no solutions. Raises :class:`StorageError`
    when they cannot be read.
    """
    if module.manifest is None:
        return None
    declared = sorted({s for e in module.manifest.exercises for s in e.solutions})
    if not declared:
        return None
    store = open_solutions(course.root / module.path)
    files: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory() as temporary:
        staging = Path(temporary) / "declared"
        for manifest_path in declared:
            logical = manifest_path.rstrip("/").removeprefix(SOLUTIONS_DIR + "/")
            store.stage(manifest_path, staging / logical)
        for path in sorted(staging.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                files[path.relative_to(staging).as_posix()] = path.read_bytes()
        everything = Path(temporary) / "all"
        store.stage_all(everything)
        for path in sorted(everything.rglob("*")):
            name = path.relative_to(everything).as_posix()
            if (
                path.is_file()
                and name not in files
                and path.suffix != ".py"
                and "__pycache__" not in path.parts
                and banned_reason(path.name) is None
            ):
                files[name] = path.read_bytes()
    if not files:
        raise StorageError(f"the solutions of '{module.id}' contain no files")
    return zip_bytes(files.items())


def course_index(course: Course) -> bytes:
    """The student-facing contents page: modules in order, minutes and objectives."""
    info = course.manifest.course
    lines = [f"# {info.name}", ""]
    if info.description:
        lines += [info.description, ""]
    total = 0
    count = 0
    sections = []
    for number, module_id in enumerate(course.manifest.modules, start=1):
        module = course.module(module_id)
        manifest = module.manifest if module else None
        if module is None or manifest is None:
            continue
        total += manifest.duration
        count += 1
        sections += [
            f"## {number}. {manifest.title}",
            "",
            f"Folder: `{module.path}/`. About {manifest.duration} minutes.",
            "",
        ]
        if manifest.objectives:
            sections += ["You will be able to:", ""]
            sections += [f"- {objective}" for objective in manifest.objectives]
            sections.append("")
    hours, minutes = divmod(total, 60)
    length = f"{hours} h {minutes} min" if hours else f"{minutes} min"
    noun = "module" if count == 1 else "modules"
    lines += [f"{count} {noun}, about {length}.", ""]
    return ("\n".join(lines + sections).rstrip() + "\n").encode("utf-8")


def index_entry(course: Course) -> Entry:
    return Entry(INDEX, "generated index", data=course_index(course))


def entry_bytes(entry: Entry) -> bytes:
    if entry.data is not None:
        return entry.data
    assert entry.source is not None
    return entry.source.read_bytes()


def write_atomic(target: Path, data: bytes) -> None:
    """Write ``data`` next to ``target`` and move it into place."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
    try:
        with os.fdopen(handle, "wb") as sink:
            sink.write(data)
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def file_records(contents: dict[str, bytes], reasons: dict[str, str]) -> list[dict[str, Any]]:
    return [
        {
            "path": path,
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "reason": reasons[path],
        }
        for path, data in sorted(contents.items())
    ]


def export_manifest(course: Course, archive: str | None, files: list[dict[str, Any]]) -> bytes:
    """The artifact manifest: what was exported, with hashes. No timestamps."""
    info = course.manifest.course
    document = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "course": info.id,
        "release": info.release,
        "archive": archive,
        "solutions_shipped": course.manifest.distribution.solutions == "zip",
        "files": files,
    }
    return (json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def archive_name(course: Course) -> str:
    info = course.manifest.course
    release = f"-{_SAFE.sub('-', info.release)}" if info.release else ""
    return f"{info.id}{release}-student.zip"
