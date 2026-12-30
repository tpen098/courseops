"""Curriculum rules: objectives, prerequisites and deck coverage."""

from __future__ import annotations

from collections.abc import Iterator

from ..discovery.inventory import ROOT_MANIFEST, Course
from ..discovery.paths import PathEscapeError, resolve_within
from ..models.diagnostics import Diagnostic
from .registry import diagnostic


def check_curriculum(course: Course) -> Iterator[Diagnostic]:
    position = {module_id: i for i, module_id in enumerate(course.manifest.modules)}
    for module in course.modules:
        manifest = module.manifest
        if manifest is None:
            continue
        if not manifest.objectives:
            yield diagnostic(
                "CR001",
                f"module '{module.id}' declares no learning objectives",
                path=module.manifest_path,
                module=module.id,
                suggestion="Add objectives to module.yaml.",
            )
        for index, prerequisite in enumerate(manifest.prerequisites):
            line = module.line_for("prerequisites", index)
            if prerequisite not in position:
                problem = f"'{prerequisite}' is not a declared module"
            elif prerequisite == module.id:
                problem = "a module cannot require itself"
            elif position[prerequisite] > module.position:
                problem = f"'{prerequisite}' comes after '{module.id}' in course.yaml"
            else:
                continue
            yield diagnostic(
                "CR002",
                f"prerequisite of '{module.id}': {problem}",
                path=module.manifest_path,
                line=line,
                module=module.id,
                suggestion="Prerequisites must be declared modules that come earlier.",
            )

    yield from _decks(course)


def _decks(course: Course) -> Iterator[Diagnostic]:
    presentations = course.manifest.presentations
    if presentations is None:
        return
    try:
        directory = resolve_within(course.root, presentations.directory)
    except PathEscapeError as error:
        yield diagnostic("ST006", str(error), path=ROOT_MANIFEST)
        return
    declared = set(course.manifest.modules)
    for index, deck in enumerate(presentations.decks):
        line = course.line_for("presentations", "decks", index)
        try:
            source = resolve_within(directory, deck.file)
        except PathEscapeError as error:
            yield diagnostic("ST006", str(error), path=ROOT_MANIFEST, line=line, item=deck.id)
            continue
        if not source.is_file():
            yield diagnostic(
                "SL001",
                f"deck '{deck.id}': {presentations.directory.rstrip('/')}/{deck.file} "
                "does not exist",
                path=ROOT_MANIFEST,
                line=line,
                item=deck.id,
            )
        for module_id in deck.modules:
            if module_id not in declared:
                yield diagnostic(
                    "SL001",
                    f"deck '{deck.id}' covers '{module_id}', which is not a declared module",
                    path=ROOT_MANIFEST,
                    line=line,
                    item=deck.id,
                )
