# Invalid References

Fixture: a schema-valid course whose references are broken.

| Where | Problem | Rule |
| --- | --- | --- |
| `course.yaml` | Suppression with unknown rule `ZZ999` | CF002 |
| `basics` | Prerequisite `functions` comes later in the course | CR002 |
| `loops` | Prerequisite `variables` is not a declared module | CR002 |
| `loops/notes/loops.md` | Links a missing file and a missing image | MD001, AS001 |
| `loops` | Exercise names a solution file that does not exist | EX001 |
| `functions` | No objectives, suppressed by a valid scoped ignore | CR001, suppressed |
