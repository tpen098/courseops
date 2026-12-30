# Numbered Modules

Fixture: module folders with optional order prefixes. The module ID drops the
prefix, so `01-introduction` is `introduction` and `02_loops` is `loops`. The
manifest lists IDs, and its order is authoritative.

| Folder | ID | Expected |
| --- | --- | --- |
| `01-introduction` | `introduction` | Fine |
| `02_loops` | `loops` | Fine; underscore separator, and `functions` names it as a prerequisite by ID |
| `04-functions` | `functions` | Warning: prefix 04 is third in the manifest, after 03 |
| `03-review` | `review` | Warning: prefix 03 is fourth in the manifest |

Expected: two order-mismatch warnings and no errors. Use the
`duplicate-module-ids` fixture for the error case.
