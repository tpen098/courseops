def test_area(candidate):
    assert candidate.load().rectangle_area(3, 4) == 12
