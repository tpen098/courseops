from grades import grade


def test_pass():
    assert grade(50) == "pass"
