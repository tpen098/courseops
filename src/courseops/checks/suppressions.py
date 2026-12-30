"""Validate ``checks.ignore`` entries and apply them to diagnostics."""

from __future__ import annotations

from collections.abc import Iterable

from ..config.manifest import Ignore
from ..config.types import check_relative
from ..models.diagnostics import Diagnostic, Suppression
from .registry import diagnostic, get_rule

MANIFEST = "course.yaml"


def validate_ignores(
    entries: Iterable[Ignore], lines: dict[int, int | None] | None = None
) -> tuple[list[Suppression], list[Diagnostic]]:
    """Return the usable suppressions and a CF002 diagnostic for each bad entry."""
    valid: list[Suppression] = []
    problems: list[Diagnostic] = []
    for index, entry in enumerate(entries):
        line = (lines or {}).get(index)
        where = f"checks.ignore[{index}]"
        rule = get_rule(entry.rule)
        problem = None
        if rule is None:
            problem = f"{where}: unknown rule '{entry.rule}'"
        elif not rule.suppressible:
            problem = f"{where}: rule {rule.id} cannot be suppressed"
        elif not entry.reason.strip():
            problem = f"{where}: a reason is required"
        else:
            try:
                path = check_relative(entry.path)
            except ValueError as error:
                problem = f"{where}: {error}"
        if problem:
            problems.append(
                diagnostic(
                    "CF002",
                    problem + "; the entry is not applied",
                    path=MANIFEST,
                    line=line,
                    suggestion="Run 'course explain CF002' for a valid entry.",
                )
            )
            continue
        assert rule is not None
        valid.append(Suppression(rule.id, path, entry.reason.strip()))
    return valid, problems


def apply_suppressions(
    diagnostics: Iterable[Diagnostic], suppressions: list[Suppression]
) -> tuple[list[Diagnostic], dict[Suppression, int]]:
    """Mark suppressed diagnostics and count how often each suppression applied.

    Unsuppressible rules are never matched, whatever the configuration says.
    """
    used = dict.fromkeys(suppressions, 0)
    result = []
    for item in diagnostics:
        rule = get_rule(item.rule)
        if rule is not None and rule.suppressible:
            for suppression in suppressions:
                if suppression.matches(item):
                    item = item.suppress(suppression.reason)
                    used[suppression] += 1
                    break
        result.append(item)
    return result, used
