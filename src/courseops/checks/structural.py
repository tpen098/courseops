"""Structural rules: required files, module folders, IDs and order prefixes."""

from __future__ import annotations

from collections.abc import Iterator

from ..discovery.inventory import MODULE_MANIFEST, ROOT_MANIFEST, Course
from ..models.diagnostics import Diagnostic
from .registry import diagnostic

README = "README.md"


def check_structure(course: Course) -> Iterator[Diagnostic]:
    if not (course.root / README).is_file():
        yield diagnostic(
            "ST003", f"the course has no {README} at its root", path=README,
            suggestion=f"Create {README} describing the course.",
        )  # fmt: skip

    modules = course.manifest.modules
    for module_id in course.missing:
        yield diagnostic(
            "ST001",
            f"module '{module_id}' is declared but no folder under modules/ resolves to it",
            path=ROOT_MANIFEST,
            line=course.line_for("modules", modules.index(module_id)),
            suggestion=f"Create modules/{module_id}/ or remove '{module_id}' from courseops.yaml.",
        )

    for module_id, folders in sorted(course.ambiguous.items()):
        names = ", ".join(folder.name for folder in folders)
        yield diagnostic(
            "ST004",
            f"folders {names} all resolve to the module ID '{module_id}'",
            path=folders[0].path,
            suggestion="Rename or remove all but one of these folders.",
        )

    declared = set(modules)
    for folder in course.directories:
        if folder.escapes:
            yield diagnostic(
                "ST006", f"module folder '{folder.name}' links outside the course",
                path=folder.path,
            )  # fmt: skip
        elif folder.id is None:
            yield diagnostic(
                "ST002",
                f"folder '{folder.name}' is not a valid module ID, so it is not part of the course",
                path=folder.path,
                suggestion="Use lowercase letters, digits and hyphens, with an optional "
                "number prefix such as 01-.",
            )
        elif folder.id not in declared:
            yield diagnostic(
                "ST002",
                f"folder '{folder.name}' (module '{folder.id}') is not listed in course.yaml",
                path=folder.path,
                suggestion=f"Add '{folder.id}' to modules in course.yaml, or move the folder.",
            )

    for module in course.modules:
        if not module.has_manifest and not module.directory.escapes:
            yield diagnostic(
                "ST003",
                f"module '{module.id}' has no {MODULE_MANIFEST}",
                path=module.manifest_path,
                module=module.id,
                suggestion="Create it with at least a title and a duration in minutes.",
            )

    yield from _prefix_order(course)


def _prefix_order(course: Course) -> Iterator[Diagnostic]:
    """Warn for each prefixed module whose prefix puts it in a different place."""
    prefixed = [m for m in course.modules if m.directory.prefix is not None]
    by_prefix = sorted(prefixed, key=lambda m: (m.directory.prefix, m.directory.name))
    for expected, actual in zip(prefixed, by_prefix, strict=True):
        if expected is not actual:
            rank = by_prefix.index(expected) + 1
            place = prefixed.index(expected) + 1
            yield diagnostic(
                "ST005",
                f"folder '{expected.directory.name}' sorts as number {rank} of the numbered "
                f"folders, but '{expected.id}' is number {place} in course.yaml",
                path=expected.directory.path,
                module=expected.id,
                suggestion="Renumber the folders to follow the order in course.yaml.",
            )
