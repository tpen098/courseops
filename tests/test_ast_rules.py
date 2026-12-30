import ast

import pytest

from courseops.adapters.python.ast_rules import check_rules
from courseops.config.manifest import AstRule

SOURCE = """
import os.path
from collections import Counter
import json as j


def total(numbers):
    result = 0
    for n in numbers:
        result += n
    return result


def short(numbers):
    return sum(numbers) + len([n for n in numbers])


class Shape:
    def area(self):
        return os.path.join("a", "b")
"""


def violations(rule: dict, source: str = SOURCE) -> list[str]:
    rules = [AstRule.model_validate({"message": "Explain it.", **rule})]
    return [v.message for v in check_rules(rules, {"s.py": ast.parse(source)})]


@pytest.mark.parametrize(
    "rule",
    [
        {"require": "For"},
        {"require": "For", "scope": "total"},
        {"forbid": "ListComp", "scope": "total"},
        {"forbid": "While"},
        {"require_def": "total"},
        {"require_def": "Shape.area"},
        {"require_import": "os"},
        {"require_import": "os.path"},
        {"require_import": "collections.Counter"},
        {"require_import": "json"},
        {"require_call": "sum", "scope": "short"},
        {"require_call": "os.path.join", "scope": "Shape"},
        {"require_call": "os.path.join", "scope": "Shape.area"},
        {"forbid_call": "sum", "scope": "total"},
    ],
)
def test_rules_that_hold(rule):
    assert violations(rule) == []


@pytest.mark.parametrize(
    "rule",
    [
        {"require": "For", "scope": "short"},
        {"forbid": "ListComp"},
        {"require_def": "average"},
        {"require_import": "math"},
        {"require_call": "print"},
        {"forbid_call": "sum"},
        {"forbid_call": "len", "scope": "short"},
    ],
)
def test_rules_that_are_broken_give_the_author_message(rule):
    [message] = violations(rule)
    assert message.startswith("Explain it. (")


def test_missing_scope_is_explained():
    [message] = violations({"require": "For", "scope": "average"})
    assert "no function or class 'average'" in message


def test_ambiguous_scope_is_explained():
    source = (
        "def f():\n    pass\n\n\nclass A:\n    def f(self):\n        pass\n\n\ndef f():\n    pass\n"
    )
    [message] = violations({"require": "Pass", "scope": "f"}, source)
    assert "defined 2 times" in message


def test_rules_see_every_file_of_a_folder_solution():
    rules = [AstRule(require_def="helper", message="Add a helper.")]
    trees = {"a.py": ast.parse("x = 1\n"), "b.py": ast.parse("def helper():\n    pass\n")}
    assert check_rules(rules, trees) == []
