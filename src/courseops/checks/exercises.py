"""Declared examples, exercises, solutions, tests and fixtures must exist."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from ..discovery.inventory import Course, Module
from ..discovery.paths import PathEscapeError, resolve_within
from ..models.diagnostics import Diagnostic
from ..storage.solutions import SOLUTION_ZIP, ZipSolutions, open_zip_solutions, storage_problems
from .registry import diagnostic


class _Finder:
    """Look up module-relative paths on disk or in the module's solution.zip."""

    def __init__(self, course: Course, module: Module) -> None:
        self.course = course
        self.module = module
        self.base = course.root / module.path
        self.problems: list[Diagnostic] = []
        self.zip: ZipSolutions | None = None
        storage = storage_problems(self.base)
        self.unusable = bool(storage)
        archive = f"{module.path}/{SOLUTION_ZIP}"
        for problem in storage:
            where = archive if problem.startswith(SOLUTION_ZIP) else module.path
            self.problems.append(
                diagnostic("EX003", f"module '{module.id}' {problem}", path=where, module=module.id)
            )
        if not self.unusable:
            self.zip = open_zip_solutions(self.base)

    def _diag(
        self, rule: str, message: str, item: str | None, where: tuple[str | int, ...] = ()
    ) -> Diagnostic:
        return diagnostic(
            rule,
            message,
            path=self.module.manifest_path,
            line=self.module.line_for(*where) if where else None,
            module=self.module.id,
            item=item,
        )

    def kind(self, relative: str, item: str) -> str | None:  # item: example or exercise ID
        """Return "file", "dir" or None. Records ST006 for paths that escape."""
        if self.unusable and relative.startswith("solutions/"):
            return "unknown"  # the storage problem is reported instead
        if self.zip is not None:
            found = self.zip.kind(relative)
            if found is not None:
                return found
        try:
            path: Path = resolve_within(self.base, relative)
        except PathEscapeError as error:
            self.problems.append(self._diag("ST006", str(error), item))
            return "escapes"
        if path.is_dir():
            return "dir"
        return "file" if path.is_file() else None

    def require(
        self,
        relative: str,
        item: str,
        label: str,
        what: str,
        where: tuple[str | int, ...],
        rule: str = "EX001",
    ) -> str | None:
        found = self.kind(relative, item)
        if found is None:
            in_zip = self.zip is not None and relative.startswith("solutions/")
            suffix = " (looked in solution.zip)" if in_zip else ""
            self.problems.append(
                self._diag(
                    rule, f"{label}: {what} '{relative}' does not exist{suffix}", item, where
                )
            )
        return found

    def report(self, label: str, message: str, item: str) -> None:
        self.problems.append(self._diag("EX001", f"{label}: {message}", item))


def _check_module(course: Course, module: Module) -> Iterator[Diagnostic]:
    manifest = module.manifest
    if manifest is None or module.directory.escapes:
        return
    finder = _Finder(course, module)
    for i, example in enumerate(manifest.examples):
        label, item, at = f"example '{example.id}'", example.id, ("examples", i)
        if (
            example.file
            and finder.require(example.file, item, label, "file", (*at, "file")) == "dir"
        ):
            finder.report(label, f"'{example.file}' is a folder, not a file", item)
        if (
            example.pytest
            and finder.require(example.pytest, item, label, "pytest folder", (*at, "pytest"))
            == "file"
        ):
            finder.report(label, "'pytest' must name a folder", item)
        for j, fixture in enumerate(example.fixtures):
            finder.require(fixture, item, label, "fixture file", (*at, "fixtures", j), "AS001")

    for i, exercise in enumerate(manifest.exercises):
        label, item, at = f"exercise '{exercise.id}'", exercise.id, ("exercises", i)
        kinds = {finder.require(exercise.starter, item, label, "starter", (*at, "starter"))}
        for j, solution in enumerate(exercise.solutions):
            kinds.add(finder.require(solution, item, label, "solution", (*at, "solutions", j)))
        for j, test in enumerate(exercise.tests):
            finder.require(test, item, label, "test", (*at, "tests", j))
        if exercise.target is not None:
            finder.require(exercise.target, item, label, "target", (*at, "target"))
        if {"file", "dir"} <= kinds:
            finder.report(label, "the starter and solutions must all be files or all folders", item)
    yield from finder.problems


def check_exercises(course: Course) -> Iterator[Diagnostic]:
    for module in course.modules:
        yield from _check_module(course, module)
