"""Python syntax rules: files must parse, except those declared broken on purpose.

Syntax is checked by compiling the source text. Nothing is executed.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from ..adapters.python.syntax import find_syntax_problem
from ..discovery.inventory import Course, Module
from ..discovery.paths import PathEscapeError, resolve_within, to_posix
from ..models.diagnostics import Diagnostic
from ..storage.solutions import StorageError, open_zip_solutions
from .registry import diagnostic
from .walk import content_files


def _intentional(course: Course, module: Module) -> dict[Path, str]:
    """Map each path declared with ``syntax_error: true`` to its example or exercise ID."""
    base = course.root / module.path
    declared: dict[Path, str] = {}
    assert module.manifest is not None
    pairs = [(e.file, e.id) for e in module.manifest.examples if e.syntax_error and e.file]
    pairs += [(x.starter, x.id) for x in module.manifest.exercises if x.syntax_error]
    for relative, item in pairs:
        try:
            declared[resolve_within(base, relative)] = item
        except PathEscapeError:
            continue  # reported by the exercise checks
    return declared


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


def _check_module(course: Course, module: Module) -> Iterator[Diagnostic]:
    base = course.root / module.path
    intentional = _intentional(course, module)
    folders = [path for path in intentional if path.is_dir()]

    for path in content_files(base, course.root, ".py"):
        if path in intentional or any(path.is_relative_to(folder) for folder in folders):
            continue
        source = _read(path)
        shown = to_posix(path, course.root)
        problem = find_syntax_problem(source, shown) if source is not None else None
        if problem:
            yield diagnostic(
                "PY001",
                problem.message,
                path=shown,
                line=problem.line,
                column=problem.column,
                module=module.id,
                suggestion="Fix the syntax, or declare 'syntax_error: true' if it is on purpose.",
            )

    yield from _zip_solutions(course, module)

    for path, item in intentional.items():
        files = sorted(content_files(path, course.root, ".py")) if path.is_dir() else [path]
        sources = [(f, _read(f)) for f in files if f.is_file()]
        if not sources:
            continue
        if all(find_syntax_problem(s, str(f)) is None for f, s in sources if s is not None):
            yield diagnostic(
                "PY005",
                f"'{to_posix(path, course.root)}' is declared with 'syntax_error: true' but parses",
                path=to_posix(path, course.root),
                module=module.id,
                item=item,
                suggestion="Restore the intended mistake or remove 'syntax_error: true'.",
            )


def _zip_solutions(course: Course, module: Module) -> Iterator[Diagnostic]:
    try:
        archive = open_zip_solutions(course.root / module.path)
    except StorageError:
        return  # reported by the exercise checks
    if archive is None or module.manifest is None:
        return
    for exercise in module.manifest.exercises:
        for solution in exercise.solutions:
            for name in archive.python_files(solution):
                shown = f"{module.path}/{name}"
                try:
                    problem = find_syntax_problem(archive.read(name), shown)
                except StorageError:
                    continue
                if problem:
                    yield diagnostic(
                        "PY001",
                        f"{problem.message} (in solution.zip)",
                        path=shown,
                        line=problem.line,
                        column=problem.column,
                        module=module.id,
                        item=exercise.id,
                    )


def check_python(course: Course) -> Iterator[Diagnostic]:
    for module in course.modules:
        if module.manifest is not None and not module.directory.escapes:
            yield from _check_module(course, module)
