# Moving an existing course over with `course migrate --dry-run`

`course migrate --dry-run` reads a course written before this toolkit and
lists what it needs to meet the repository contract. It never changes
anything; without `--dry-run` it refuses. Applying the changes is a separate,
reviewed step that you make by hand or in a pull request.

```bash
course migrate --dry-run --root ../old-course
course migrate --dry-run --root ../old-course --format json
```

The report groups its findings:

| Group | Examples |
| --- | --- |
| Rename | `day_02/` to `modules/02-loops/`, `exercise/` to `exercises/`, `solution/` to `solutions/` |
| Write | `course.yaml` with the module IDs in order, one `module.yaml` per module |
| Re-pack | a `solution.zip` whose entries sit inside a `solution/` folder |
| Declare | `_v2` files as alternative solutions, a module-level `requirements.txt` kept as the module's own, starters that do not parse as `syntax_error: true`, notes folders with tests as `pytest` examples, folder starters as folder exercises, entries of an existing `tests/programs.json` or an `EXPECTED_ERRORS` table as examples |
| Delete later | committed slide PDFs, once the delivery workflow builds them |
| Decide by hand | a folder name with no topic, expected failures with no exception type, output comparisons between programs |

## Order of work

1. Merge open work in the old course first, so the migration runs on one
   settled tree.
2. Run the report and keep it with the migration pull request.
3. Rename folders, write the manifests, re-pack archives and translate the
   old harness into declarations.
4. Run `course check` and `course test` until both pass, then remove the old
   harness and committed PDFs.

Never relax a check to make a course pass. If something real does not fit,
suppress the rule with a reason in `course.yaml` (see
[configuration](configuration.md)).
