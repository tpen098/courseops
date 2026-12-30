"""The rule registry is complete and every entry explains itself."""

import pytest

from courseops.checks.registry import RULES, diagnostic, get_rule
from courseops.models.diagnostics import Severity

UNSUPPRESSIBLE = {"CF001", "CF002", "ST006", "EX003"}


def test_registry_has_every_documented_rule():
    expected = {
        *(f"ST00{i}" for i in range(1, 7)),
        "CF001", "CF002", "CR001", "CR002", "MD001", "AS001", "AS002", "EX001", "EX002", "EX003",
        *(f"PY00{i}" for i in range(1, 6)),
        "SL001", "SL002", "SL003", "DS001", "DS002",
    }  # fmt: skip
    assert set(RULES) == expected


@pytest.mark.parametrize("rule", RULES.values(), ids=lambda r: r.id)
def test_every_rule_is_explained(rule):
    assert rule.title and rule.explanation and rule.remediation and rule.example
    assert rule.suppressible is (rule.id not in UNSUPPRESSIBLE)


def test_lookup_ignores_case_and_diagnostic_uses_default_severity():
    assert get_rule(" py005 ").id == "PY005"
    assert get_rule("ZZ999") is None
    assert diagnostic("ST002", "x").severity is Severity.WARNING


def test_rule_reference_matches_the_registry():
    from pathlib import Path

    from courseops.checks.registry import rules_markdown

    docs = Path(__file__).parent.parent / "docs" / "reference" / "rules.md"
    assert docs.read_text(encoding="utf-8") == rules_markdown(), (
        "regenerate with: uv run course explain --all > docs/reference/rules.md"
    )
