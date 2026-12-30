from library_app.catalogue import Catalogue


def test_starts_empty():
    assert Catalogue().count() == 0
