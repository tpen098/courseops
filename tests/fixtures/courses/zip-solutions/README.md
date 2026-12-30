# Zip Solutions

Fixture: a valid course whose solutions live in a canonical `solution.zip`.
Entries are relative to the logical `solutions/` directory, so
`rectangle_area.py` in the archive is `solutions/rectangle_area.py` in the
manifest. `rectangle_area_v2.py` imports the nested `helpers/shapes.py`, so
staging must keep nested paths. The exercise and tests match the
`python-only` fixture, and both solutions must pass the same tests.
