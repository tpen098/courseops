"""Slidev sources: every slide part, code snippet and image a deck uses must exist."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from ..adapters.slidev.sources import deck_references
from ..discovery.inventory import Course
from ..discovery.paths import PathEscapeError, is_within, resolve_within, to_posix
from ..models.diagnostics import Diagnostic
from .references import local_target, markdown_links
from .registry import diagnostic

_MAX_FILES = 500  # parts importing parts: stop well before a runaway


def _problem(path: Path, root: Path, project: Path | None = None) -> str | None:
    if not is_within(path, root):
        return "points outside the course"
    if project is not None and not is_within(path, project):
        return "points outside the deck's folder, which Slidev refuses"
    if not path.is_file():
        return "points to a file that does not exist"
    return None


def _scan(course: Course, directory: Path, deck: str, path: Path) -> Iterator[Diagnostic | Path]:
    """Yield diagnostics for one file, and the part files it imports."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        yield diagnostic(
            "SL001",
            f"deck '{deck}': cannot read the file: {error}",
            path=to_posix(path, course.root),
            item=deck,
        )
        return
    shown = to_posix(path, course.root)
    for reference in deck_references(text):
        base = directory if reference.from_root else path.parent
        target = base / reference.target
        project = directory if reference.kind == "snippet" else None
        problem = _problem(target, course.root, project)
        if problem is not None:
            what = "slide part" if reference.kind == "part" else "code snippet"
            yield diagnostic(
                "SL003",
                f"deck '{deck}': {what} '{reference.target}' {problem}",
                path=shown,
                line=reference.line,
                item=deck,
            )
        elif reference.kind == "part":
            yield target
    for line, is_image, raw in markdown_links(text):
        target_text = local_target(raw) if is_image else None
        if target_text is None:
            continue
        if target_text.startswith("/"):
            target = directory / "public" / target_text.lstrip("/")
        else:
            target = path.parent / target_text
        problem = _problem(target, course.root)
        if problem is not None:
            yield diagnostic(
                "SL003",
                f"deck '{deck}': image '{raw}' {problem}",
                path=shown,
                line=line,
                item=deck,
            )


def check_presentations(course: Course) -> Iterator[Diagnostic]:
    presentations = course.manifest.presentations
    if presentations is None:
        return
    try:
        directory = resolve_within(course.root, presentations.directory)
    except PathEscapeError:
        return  # reported by the curriculum check
    for deck in presentations.decks:
        try:
            source = resolve_within(directory, deck.file)
        except PathEscapeError:
            continue
        if not source.is_file():
            continue  # reported by the curriculum check
        # Slidev's root for a deck is the folder of its entry file.
        deck_root = source.parent
        seen = {source.resolve()}
        pending = [source]
        while pending and len(seen) <= _MAX_FILES:
            for found in _scan(course, deck_root, deck.id, pending.pop(0)):
                if isinstance(found, Path):
                    if found.resolve() not in seen:
                        seen.add(found.resolve())
                        pending.append(found)
                else:
                    yield found
