"""Scoped suppressions: exact rule, path scope, mandatory reason."""

import pytest

from courseops.checks.suppressions import apply_suppressions, validate_ignores
from courseops.config.manifest import Ignore
from courseops.models.diagnostics import Diagnostic, Severity, Suppression


def warn(rule="CR001", path="modules/review/module.yaml"):
    return Diagnostic(rule, Severity.WARNING, "message", path=path)


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        (Ignore(rule="ZZ999", path="modules/", reason="r"), "unknown rule"),
        (Ignore(rule="CF001", path="modules/", reason="r"), "cannot be suppressed"),
        (Ignore(rule="CR001", path="modules/", reason=" "), "reason is required"),
        (Ignore(rule="CR001", path="../x", reason="r"), "'..'"),
    ],
)
def test_invalid_entries_become_cf002(entry, expected):
    valid, problems = validate_ignores([entry], {0: 7})
    assert valid == []
    assert problems[0].rule == "CF002" and problems[0].line == 7
    assert expected in problems[0].message


def test_folder_scope_covers_descendants_not_siblings():
    scope = Suppression("CR001", "modules/review/", "reason")
    assert scope.matches(warn())
    assert scope.matches(warn(path="modules/review"))
    assert not scope.matches(warn(path="modules/review-extra/module.yaml"))
    assert not scope.matches(warn(rule="CR002"))
    assert not scope.matches(Diagnostic("CR001", Severity.WARNING, "no path"))


def test_apply_marks_and_counts_and_never_touches_unsuppressible_rules():
    everything = Suppression("CF001", "modules/", "reason")
    scoped = Suppression("CR001", "modules/", "reason")
    found, used = apply_suppressions(
        [warn(), warn("CF001", "modules/x/module.yaml")], [everything, scoped]
    )
    assert found[0].suppressed == "reason"
    assert found[1].suppressed is None
    assert used == {everything: 0, scoped: 1}
