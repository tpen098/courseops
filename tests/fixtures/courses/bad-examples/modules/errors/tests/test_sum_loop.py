def test_total(candidate):
    assert candidate.load().total([1, 2, 3]) == 6
