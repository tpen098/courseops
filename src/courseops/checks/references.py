"""Local Markdown links and images must point at files inside the course."""

from __future__ import annotations

import posixpath
import re
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote

from ..discovery.inventory import Course
from ..discovery.paths import is_within, to_posix
from ..distribution.selection import INDEX, PDF_FOLDER
from ..models.diagnostics import Diagnostic
from .registry import diagnostic
from .walk import content_files

_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_INLINE_CODE = re.compile(r"(`+)(?:(?!\1).)+\1")
_LINK = re.compile(
    r"(!?)\[(?:[^\]\\]|\\.)*\]\(\s*(<[^>]*>|[^\s)]+)(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\s*\)"
)
_DEFINITION = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(<[^>]*>|\S+)")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def markdown_links(text: str) -> Iterator[tuple[int, bool, str]]:
    """Yield ``(line, is_image, target)`` for links outside code blocks and spans."""
    fence: str | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        opened = _FENCE.match(line)
        if fence is not None:
            if opened and opened.group(1)[0] == fence[0] and len(opened.group(1)) >= len(fence):
                fence = None
            continue
        if opened:
            fence = opened.group(1)
            continue
        line = _INLINE_CODE.sub("", line)
        definition = _DEFINITION.match(line)
        if definition:
            yield number, False, definition.group(1)
            continue
        for match in _LINK.finditer(line):
            yield number, match.group(1) == "!", match.group(2)


def local_target(target: str) -> str | None:
    target = target.strip("<>").strip()
    if not target or target.startswith(("#", "//")) or _SCHEME.match(target):
        return None
    target = target.split("#", 1)[0].split("?", 1)[0]
    return unquote(target) or None


def generated_paths(course: Course) -> set[str]:
    """Return the student files that ``course export`` writes, relative to the course root.

    A student README can link to them although they do not exist in the
    authoring repository: the course index, each deck's PDF and, when
    solutions ship, each module's ``solution.zip``.
    """
    manifest = course.manifest
    paths = {INDEX}
    presentations = manifest.presentations
    if presentations and manifest.distribution.include_pdfs:
        paths.update(f"{PDF_FOLDER}/{deck.id}.pdf" for deck in presentations.decks)
    if manifest.distribution.solutions == "zip":
        paths.update(
            f"{module.path}/solution.zip"
            for module in course.modules
            if module.manifest is not None and module.manifest.exercises
        )
    return paths


def _generated(resolved: Path, root: Path, generated: set[str]) -> bool:
    return posixpath.normpath(to_posix(resolved, root)) in generated


def _check_file(
    course: Course, path: Path, module: str | None, generated: set[str]
) -> Iterator[Diagnostic]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return
    shown = to_posix(path, course.root)
    for line, is_image, raw in markdown_links(text):
        target = local_target(raw)
        if target is None:
            continue
        base = course.root if target.startswith("/") else path.parent
        resolved = base / target.lstrip("/")
        rule = "AS001" if is_image else "MD001"
        what = "image" if is_image else "link"
        if not is_within(resolved, course.root):
            problem = f"{what} '{raw}' points outside the course"
        elif not resolved.exists() and not _generated(resolved, course.root, generated):
            problem = f"{what} '{raw}' points to a file that does not exist"
        else:
            continue
        yield diagnostic(rule, problem, path=shown, line=line, module=module)


def check_references(course: Course) -> Iterator[Diagnostic]:
    generated = generated_paths(course)
    yield from (
        _check_file(course, course.root / "README.md", None, generated)
        if (course.root / "README.md").is_file()
        else ()
    )
    for module in course.modules:
        if module.directory.escapes:
            continue
        base = course.root / module.path
        for path in content_files(base, course.root, ".md"):
            yield from _check_file(course, path, module.id, generated)
