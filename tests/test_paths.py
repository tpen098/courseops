"""Path containment for manifest paths."""

import os

import pytest

from courseops.config.types import check_relative
from courseops.discovery.paths import PathEscapeError, resolve_within


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("notes/a.py", "notes/a.py"),
        ("./notes//a.py", "notes/a.py"),
        ("notes/parametrize/", "notes/parametrize/"),
        ("notes/./x/../", None),
    ],
)
def test_check_relative_normalizes(value, expected):
    if expected is None:
        with pytest.raises(ValueError):
            check_relative(value)
    else:
        assert check_relative(value) == expected


@pytest.mark.parametrize(
    "value", ["", " ", "/etc/passwd", "C:/x", "a\\b", "../x", "a/../../b", "."]
)
def test_check_relative_rejects(value):
    with pytest.raises(ValueError):
        check_relative(value)


def test_resolve_within_rejects_symlink_escape(tmp_path):
    base = tmp_path / "course"
    base.mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("x = 1\n")
    try:
        os.symlink(outside, base / "link.py")
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(PathEscapeError):
        resolve_within(base, "link.py")
    assert resolve_within(base, "missing.py") == base / "missing.py"
