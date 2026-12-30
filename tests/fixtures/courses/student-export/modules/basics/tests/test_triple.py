def test_triple(candidate):
    assert candidate.load().triple(2) == 6
