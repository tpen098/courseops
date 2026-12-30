# Unsafe Archives

Fixture: each module's `solution.zip` breaks one archive safety rule. Reading
or staging any of them must fail with EX003 and must never write
outside the staging directory. The archives are written by
`tests/fixtures/build_archives.py`.

| Module | Archive problem |
| --- | --- |
| `traversal` | Entry `../../escape.py` climbs out of the staging directory |
| `absolute` | Entry `/tmp/absolute.py` is an absolute path |
| `duplicate` | Two entries named `rectangle_area.py` with different content |
| `symlink` | Entry `outside.py` is a symbolic link pointing outside |
| `expansion` | Entry `padding.txt` expands from about 8 KB to 8 MiB |
