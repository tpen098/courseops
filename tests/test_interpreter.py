import sys

import pytest

from courseops.adapters.python.interpreter import (
    InterpreterError,
    RequiresError,
    satisfies,
    select_interpreter,
)


@pytest.mark.parametrize(
    ("version", "requires", "expected"),
    [
        ((3, 12, 1), ">=3.12", True),
        ((3, 11, 9), ">=3.12", False),
        ((3, 12, 0), ">=3.12,<3.13", True),
        ((3, 13, 0), ">=3.12,<3.13", False),
        ((3, 12, 4), "==3.12.*", True),
        ((3, 13, 0), "==3.12.*", False),
        ((3, 13, 0), "!=3.12.*", True),
        ((3, 12, 4), "~=3.12", True),
        ((4, 0, 0), "~=3.12", False),
        ((3, 12, 0), "==3.12", True),
    ],
)
def test_satisfies(version, requires, expected):
    assert satisfies(version, requires) is expected


def test_unsupported_specifier():
    with pytest.raises(ValueError):
        satisfies((3, 12, 0), "latest")


def test_selects_the_running_python(tmp_path):
    found = select_interpreter([sys.executable], ">=3.12", tmp_path)
    assert found.version == tuple(sys.version_info[:3])
    assert found.has_pytest


def test_missing_python(tmp_path):
    with pytest.raises(InterpreterError, match="not available"):
        select_interpreter(["no-such-python-xyz"], None, tmp_path)


def test_python_that_fails_to_start(tmp_path):
    with pytest.raises(InterpreterError, match="did not start"):
        select_interpreter([sys.executable, "-c", "raise SystemExit(1)", "--"], None, tmp_path)


def test_wrong_version(tmp_path):
    with pytest.raises(InterpreterError, match="requires >=99"):
        select_interpreter([sys.executable], ">=99", tmp_path)


def test_bad_requires_is_a_config_problem(tmp_path):
    with pytest.raises(RequiresError):
        select_interpreter([sys.executable], "soon", tmp_path)
