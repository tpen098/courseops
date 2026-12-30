# Solution Storage

Fixture: solution storage that needs fixing before anything runs. Both modules report EX003.

- `wrapped`: the archive keeps its files under an extra `solution/` folder, as some older courses do. The manifest path `solutions/rectangle_area.py` does not resolve; the archive needs migrating to the canonical layout.
- `both`: the module has a `solutions/` directory and a `solution.zip`. Only one format is allowed per module.
