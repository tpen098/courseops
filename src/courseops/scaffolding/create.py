"""Generate a new course or module. Never overwrites an existing path."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from ..config.loader import ConfigError
from ..config.types import SLUG_PATTERN
from ..config.validate import read_course_manifest
from ..discovery.inventory import (
    MODULE_MANIFEST,
    MODULES_DIR,
    ROOT_MANIFEST,
    scan_module_directories,
)
from . import templates

_PREFIX_STYLE = re.compile(r"^(\d+)([-_])")


class ScaffoldError(Exception):
    """The request would overwrite something or is invalid."""


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _title(module_id: str) -> str:
    return module_id.replace("-", " ").capitalize()


def _quote(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)  # a JSON string is a valid YAML scalar


def _write_new(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def init_course(
    destination: Path,
    course_id: str | None = None,
    name: str | None = None,
    workflows: bool = True,
) -> list[Path]:
    """Create a minimal course in ``destination`` and return the files written.

    ``destination`` must not exist or must be an empty folder.
    """
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise ScaffoldError(f"{destination} already exists and is not an empty folder")
    course_id = course_id or slugify(destination.resolve().name)
    if not SLUG_PATTERN.match(course_id):
        raise ScaffoldError(
            f"'{course_id}' is not a valid course ID; pass --id with lowercase letters, "
            "digits and hyphens"
        )
    name = name or course_id.replace("-", " ").title()
    files = {
        ROOT_MANIFEST: templates.COURSE_YAML.format(id=course_id, name=_quote(name)),
        "README.md": templates.README.format(name=name),
        ".gitignore": templates.GITIGNORE,
        f"{MODULES_DIR}/introduction/{MODULE_MANIFEST}": templates.INTRODUCTION_YAML,
        f"{MODULES_DIR}/introduction/notes/introduction.md": templates.INTRODUCTION_MD,
        f"{MODULES_DIR}/introduction/notes/hello.py": templates.HELLO_PY,
    }
    if workflows:
        files[".github/workflows/delivery.yml"] = templates.DELIVERY_WORKFLOW.format(
            source=templates.TOOL_SOURCE
        )
        files[".github/workflows/checks.yml"] = templates.CHECKS_WORKFLOW.format(
            source=templates.TOOL_SOURCE
        )
    written = []
    for relative, text in files.items():
        path = destination / relative
        _write_new(path, text)
        written.append(path)
    return written


@dataclass(frozen=True)
class AddedModule:
    folder: Path
    manifest: Path


def _folder_name(root: Path, module_id: str, after: str | None) -> str:
    """Follow the course's numbering when its module folders carry order prefixes."""
    folders = [d for d in scan_module_directories(root) if d.prefix is not None]
    if not folders:
        return module_id
    style = _PREFIX_STYLE.match(folders[-1].name)
    assert style is not None
    width, separator = len(style.group(1)), style.group(2)
    by_id = {d.id: d for d in folders}
    if after is not None and after in by_id:
        number = (by_id[after].prefix or 0) + 1
    else:
        number = max(d.prefix or 0 for d in folders) + 1
    return f"{number:0{width}d}{separator}{module_id}"


def add_module(
    root: Path,
    module_id: str,
    after: str | None = None,
    title: str | None = None,
    duration: int = 60,
) -> AddedModule:
    """Create a module folder with a ``module.yaml`` and list it in ``course.yaml``.

    The ID goes at the end of the modules list, or right after ``after``. The
    rest of ``course.yaml``, comments included, is left as it is.
    """
    if not SLUG_PATTERN.match(module_id):
        raise ScaffoldError(f"'{module_id}' is not a valid module ID")
    if duration <= 0:
        raise ScaffoldError("duration must be a positive number of minutes")
    manifest_path = root / ROOT_MANIFEST
    try:
        manifest, source = read_course_manifest(manifest_path)
    except ConfigError as error:
        raise ScaffoldError(f"course.yaml is invalid: {error}") from None
    modules = manifest.modules
    if module_id in modules:
        raise ScaffoldError(f"'{module_id}' is already listed in course.yaml")
    if any(d.id == module_id for d in scan_module_directories(root)):
        raise ScaffoldError(f"a folder for '{module_id}' already exists under modules/")
    if after is not None and after not in modules:
        raise ScaffoldError(f"--after: '{after}' is not listed in course.yaml")

    anchor = modules.index(after) if after is not None else len(modules) - 1
    anchor_line = source.line_for(("modules", anchor))
    if anchor_line is None or anchor_line == source.line_for(("modules",)):
        raise ScaffoldError(
            "course.yaml lists modules on one line; add the ID by hand, one item per line"
        )
    text = manifest_path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    anchor_text = lines[anchor_line - 1]
    indent = anchor_text[: len(anchor_text) - len(anchor_text.lstrip())]
    newline = "\r\n" if anchor_text.endswith("\r\n") else "\n"
    if not anchor_text.endswith(("\n", "\r")):
        lines[anchor_line - 1] = anchor_text + newline
    lines.insert(anchor_line, f"{indent}- {module_id}{newline}")
    updated = "".join(lines)

    folder = root / MODULES_DIR / _folder_name(root, module_id, after)
    module_manifest = folder / MODULE_MANIFEST
    _write_new(
        module_manifest,
        templates.MODULE_YAML.format(title=_quote(title or _title(module_id)), duration=duration),
    )
    try:
        manifest_path.write_text(updated, encoding="utf-8", newline="")
        new_order = read_course_manifest(manifest_path)[0].modules
        expected = [*modules[: anchor + 1], module_id, *modules[anchor + 1 :]]
        if new_order != expected:
            raise ScaffoldError("could not insert the module ID into course.yaml safely")
    except (ConfigError, ScaffoldError, OSError) as error:
        manifest_path.write_text(text, encoding="utf-8", newline="")
        module_manifest.unlink()
        folder.rmdir()
        raise ScaffoldError(f"course.yaml was not changed: {error}") from None
    return AddedModule(folder, module_manifest)
