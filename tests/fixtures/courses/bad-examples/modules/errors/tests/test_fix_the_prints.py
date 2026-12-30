def test_prints_two_lines(candidate):
    result = candidate.run()
    assert result.stdout == "one\ntwo\n"
