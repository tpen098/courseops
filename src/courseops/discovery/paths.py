"""Path containment: every declared path must stay inside its base directory."""

from __future__ import annotations

from pathlib import Path

from ..config.types import check_relative

__all__ = ["PathEscapeError", "check_relative", "is_within", "resolve_within", "to_posix"]


class PathEscapeError(ValueError):
    """A path leaves the directory it must stay in."""


def is_within(path: Path, base: Path) -> bool:
    """Return whether ``path`` resolves inside ``base``, following symlinks."""
    try:
        path.resolve().relative_to(base.resolve())
    except ValueError:
        return False
    return True


def resolve_within(base: Path, relative: str) -> Path:
    """Join ``relative`` to ``base`` and refuse anything that resolves outside.

    Symlinks are followed, so a link inside ``base`` that points elsewhere is
    rejected. The path does not need to exist.
    """
    candidate = base / check_relative(relative).rstrip("/")
    if not is_within(candidate, base):
        raise PathEscapeError(f"'{relative}' resolves outside '{base.name}'")
    return candidate


def to_posix(path: Path, root: Path) -> str:
    """Return ``path`` relative to ``root`` with ``/`` separators."""
    return path.relative_to(root).as_posix()
