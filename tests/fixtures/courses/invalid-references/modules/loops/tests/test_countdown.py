def test_countdown(candidate):
    assert candidate.load().countdown(3) == [3, 2, 1]
