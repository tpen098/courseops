def test_area(candidate):
    module = candidate.load()
    assert module.rectangle_area(3, 4) == 12


def test_zero(candidate):
    module = candidate.load()
    assert module.rectangle_area(0, 5) == 0
