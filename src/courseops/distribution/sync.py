"""Sync the student export into a checked-out student repository.

The sync writes and updates exported files, removes files that an earlier
sync wrote and that are no longer exported, and leaves every other file in the
target alone. It records what it wrote in ``.course-sync.json`` and never
commits or pushes.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from ..discovery.paths import is_within
from .packaging import write_atomic

SYNC_MANIFEST = ".course-sync.json"
SYNC_SCHEMA_VERSION = 1


class SyncError(Exception):
    """The target cannot be synced at all."""


@dataclass
class SyncPlan:
    write: list[str] = field(default_factory=list)  # new or changed files
    unchanged: list[str] = field(default_factory=list)
    remove: list[str] = field(default_factory=list)  # written earlier, no longer exported
    refused: list[tuple[str, str]] = field(default_factory=list)


def check_target(target: Path, course_root: Path) -> Path:
    """Return the resolved target, or raise :class:`SyncError` when it is unsafe."""
    if not target.is_dir():
        raise SyncError(f"{target} is not a folder; check out the student repository first")
    resolved = target.resolve()
    if is_within(resolved, course_root) or is_within(course_root, resolved):
        raise SyncError(
            f"{target} is inside the authoring repository or contains it; sync into a "
            "separate checkout of the student repository"
        )
    return resolved


def read_manifest(target: Path) -> dict[str, str]:
    """Return the files an earlier sync wrote, as ``{path: sha256}``."""
    path = target / SYNC_MANIFEST
    if not path.is_file():
        return {}
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        files = document["files"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SyncError(f"{SYNC_MANIFEST} in {target} is unreadable: {error}") from None
    if not isinstance(files, dict):
        raise SyncError(f"{SYNC_MANIFEST} in {target} is not a sync manifest")
    if document.get("schema_version") != SYNC_SCHEMA_VERSION:
        raise SyncError(
            f"{SYNC_MANIFEST} in {target} has schema version "
            f"{document.get('schema_version')!r}, which this version cannot read"
        )
    return {str(k): str(v) for k, v in files.items()}


def _safe(target: Path, relative: str) -> str | None:
    """Return why ``relative`` cannot be written in ``target``, or None."""
    parts = relative.split("/")
    if not relative or ".." in parts or parts[0] in ("", ".git") or relative == SYNC_MANIFEST:
        return "not a path the sync may write"
    current = target
    for part in parts:
        current = current / part
        if current.is_symlink():
            return "a symbolic link in the student repository is in the way"
    if current.is_dir():
        return "a folder in the student repository is in the way"
    return None


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def plan_sync(target: Path, contents: dict[str, bytes]) -> SyncPlan:
    previous = read_manifest(target)
    plan = SyncPlan()
    for relative, data in sorted(contents.items()):
        problem = _safe(target, relative)
        if problem is not None:
            plan.refused.append((relative, problem))
            continue
        existing = target / relative
        if existing.is_file() and _digest(existing.read_bytes()) == _digest(data):
            plan.unchanged.append(relative)
        else:
            plan.write.append(relative)
    for relative in sorted(set(previous) - set(contents)):
        if _safe(target, relative) is None and (target / relative).is_file():
            plan.remove.append(relative)
    return plan


def _prune(target: Path, relative: str) -> None:
    """Remove folders that the removal of ``relative`` left empty."""
    folder = (target / relative).parent
    while folder != target and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


def apply_sync(target: Path, course: str, contents: dict[str, bytes], plan: SyncPlan) -> None:
    for relative in plan.write:
        write_atomic(target / relative, contents[relative])
    for relative in plan.remove:
        (target / relative).unlink()
        _prune(target, relative)
    synced = {r: _digest(contents[r]) for r in [*plan.write, *plan.unchanged]}
    document = {
        "schema_version": SYNC_SCHEMA_VERSION,
        "course": course,
        "files": dict(sorted(synced.items())),
    }
    data = (json.dumps(document, indent=2) + "\n").encode("utf-8")
    write_atomic(target / SYNC_MANIFEST, data)
