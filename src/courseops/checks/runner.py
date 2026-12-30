"""Orchestrate static checks: load the course, run each check, apply suppressions."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from ..config.loader import ConfigError, ConfigIssue
from ..discovery.changes import ChangesError, changed_files
from ..discovery.inventory import ROOT_MANIFEST, Course, RootNotFoundError, find_root, load_course
from ..discovery.summary import summarize
from ..models.diagnostics import Diagnostic
from ..models.result import Result
from .curriculum import check_curriculum
from .exercises import check_exercises
from .presentations import check_presentations
from .python import check_python
from .references import check_references
from .registry import diagnostic
from .structural import check_structure
from .suppressions import apply_suppressions, validate_ignores

Check = Callable[[Course], Iterable[Diagnostic]]

# Rules about the course as a whole, reported whatever the module selection.
CROSS_MODULE_RULES = frozenset({"CF001", "CR002"})

# Checks run in this order. Each returns diagnostics and never runs course code.
CHECKS: list[Check] = [
    check_structure,
    check_curriculum,
    check_presentations,
    check_references,
    check_exercises,
    check_python,
]


@dataclass(frozen=True)
class CheckOptions:
    root: Path | None = None  # explicit project root; otherwise search upwards
    modules: tuple[str, ...] = ()  # limit module-level diagnostics to these IDs
    changed: bool = False  # limit them to modules with files changed since ``since``
    since: str | None = None  # Git ref; defaults to the merge base with the default branch
    warnings_as_errors: bool = False


def config_issue(issue: ConfigIssue, module: str | None = None) -> Diagnostic:
    """Turn a manifest loading issue into a CF001 diagnostic."""
    where = f"{issue.location}: " if issue.location else ""
    return diagnostic(
        "CF001", f"{where}{issue.message}", path=issue.file, line=issue.line, module=module
    )


def locate(options: CheckOptions) -> Path:
    """Return the course root. Raises RootNotFoundError."""
    if options.root is not None:
        if not (options.root / ROOT_MANIFEST).is_file():
            raise RootNotFoundError(f"no {ROOT_MANIFEST} in {options.root}")
        return options.root.resolve()
    return find_root(Path.cwd())


def open_course(result: Result, options: CheckOptions) -> Course | None:
    """Find and load the course, recording problems on ``result``."""
    try:
        root = locate(options)
    except RootNotFoundError as error:
        result.invalid = str(error)
        return None
    try:
        course = load_course(root)
    except ConfigError as error:
        result.diagnostics.extend(config_issue(issue) for issue in error.issues)
        return None
    result.course = course.manifest.course.id
    result.module_order = {module_id: i for i, module_id in enumerate(course.manifest.modules)}
    unknown = [m for m in options.modules if m not in course.manifest.modules]
    if unknown:
        result.invalid = f"unknown module ID: {', '.join(unknown)}"
        return None
    result.modules = list(options.modules or course.manifest.modules)
    if options.changed:
        try:
            changed = changed_files(course.root, options.since)
        except ChangesError as error:
            if error.tooling:
                result.tooling = str(error)
            else:
                result.invalid = str(error)
            return None
        touched = {m.id for m in course.modules if any(p.startswith(m.path + "/") for p in changed)}
        result.modules = [m for m in result.modules if m in touched]
    return course


def module_config_issues(course: Course) -> Iterable[Diagnostic]:
    for module in course.modules:
        for issue in module.issues:
            yield config_issue(issue, module.id)


def run_check(options: CheckOptions, checks: list[Check] | None = None) -> Result:
    """Run every static check and return the result."""
    started = time.perf_counter()
    result = Result("check")
    course = open_course(result, options)
    if course is not None:
        manifest = course.manifest
        lines = {
            i: course.line_for("checks", "ignore", i) for i in range(len(manifest.checks.ignore))
        }
        suppressions, problems = validate_ignores(manifest.checks.ignore, lines)
        found = [*module_config_issues(course), *problems]
        for check in CHECKS if checks is None else checks:
            found.extend(check(course))
        selected = set(result.modules)
        found = [
            d
            for d in found
            if d.module is None or d.module in selected or d.rule in CROSS_MODULE_RULES
        ]
        found, result.suppressions = apply_suppressions(found, suppressions)
        if options.warnings_as_errors or manifest.checks.warnings_as_errors:
            found = [d.escalate() for d in found]
        result.diagnostics = found
    result.sort()
    result.duration_ms = round((time.perf_counter() - started) * 1000)
    return result


def run_info(options: CheckOptions) -> Result:
    """Summarize the course. Invalid manifests are reported, never guessed around."""
    started = time.perf_counter()
    result = Result("info")
    course = open_course(result, options)
    if course is not None:
        result.diagnostics = list(module_config_issues(course))
        result.data = summarize(course)
    result.sort()
    result.duration_ms = round((time.perf_counter() - started) * 1000)
    return result
