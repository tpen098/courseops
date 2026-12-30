from library_app.catalogue import Catalogue


def test_add_and_count():
    catalogue = Catalogue()
    catalogue.add("Dune")
    catalogue.add("Emma")
    assert catalogue.count() == 2


def test_main_prints_count(candidate):
    result = candidate.run("main.py")
    assert result.stdout == "1\n"
