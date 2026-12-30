import pytest
from validator import is_valid_age


@pytest.mark.parametrize(
    ("age", "expected"),
    [(0, True), (130, True), (-1, False), (131, False), ("30", False)],
)
def test_is_valid_age(age, expected):
    assert is_valid_age(age) is expected
