import pytest
from grades import grade


@pytest.mark.parametrize(("score", "expected"), [(50, "pass"), (49, "fail"), (100, "pass")])
def test_grade(score, expected):
    assert grade(score) == expected
