# Duplicate Module IDs

Fixture: `modules/01-basics/` and `modules/basics/` both resolve to the ID
`basics`. That is an error, because the manifest cannot say which folder it
means. `02_loops` is fine.
