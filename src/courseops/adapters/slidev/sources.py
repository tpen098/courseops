"""Find the files a Slidev deck pulls in, without running Slidev.

This reads the two kinds of import that a missing file breaks at build time:
slide parts (``src:`` in a slide's frontmatter) and code snippets
(``<<< @/path``). It does not try to be a Slidev parser: anything dynamic is
left alone rather than guessed at.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_SEPARATOR = re.compile(r"^---\s*$")
_YAML_LINE = re.compile(r"^(?:[A-Za-z_][\w-]*\s*:|\s+\S|-\s|\s*$)")
_SRC = re.compile(r"^src\s*:\s*(['\"]?)(.+?)\1\s*$")
_SNIPPET = re.compile(r"^\s{0,3}<<<\s+(\S+)")


@dataclass(frozen=True)
class SourceReference:
    line: int
    kind: str  # "part" or "snippet"
    target: str  # as written: a part path, or a snippet path after "@/"
    from_root: bool  # part paths starting with "/" and every snippet start at the slides folder


def _frontmatter_end(lines: list[str], start: int) -> int | None:
    """Return the index of the ``---`` closing a frontmatter block opened before ``start``."""
    for index in range(start, len(lines)):
        if _SEPARATOR.match(lines[index]):
            return index
        if not _YAML_LINE.match(lines[index]):
            return None
    return None


def _snippet_target(token: str) -> str | None:
    if not token.startswith("@/"):
        return None  # relative snippets and expressions are not checked
    target = token[2:].split("#", 1)[0]
    return target or None


def deck_references(text: str) -> Iterator[SourceReference]:
    """Yield the part and snippet references in one deck or part file."""
    lines = text.splitlines()
    fence: str | None = None
    index = 0
    while index < len(lines):
        line = lines[index]
        opened = _FENCE.match(line)
        if fence is not None:
            if opened and opened.group(1)[0] == fence[0] and len(opened.group(1)) >= len(fence):
                fence = None
            index += 1
            continue
        if opened:
            fence = opened.group(1)
            index += 1
            continue
        if _SEPARATOR.match(line):
            end = _frontmatter_end(lines, index + 1)
            if end is not None:
                for offset, item in enumerate(lines[index + 1 : end], start=index + 2):
                    match = _SRC.match(item)
                    if match:
                        target = match.group(2).strip()
                        yield SourceReference(
                            offset, "part", target.lstrip("/"), target.startswith("/")
                        )
                index = end + 1
                continue
        snippet = _SNIPPET.match(line)
        if snippet:
            target = _snippet_target(snippet.group(1))
            if target is not None:
                yield SourceReference(index + 1, "snippet", target, True)
        index += 1
