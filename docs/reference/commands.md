# Commands

The command is `course`. Every command looks for the nearest `course.yaml` at
or above the current folder, or takes `--root PATH`. Run `course COMMAND --help`
for every option.

| Command | What it does | Options |
| --- | --- | --- |
| `course init DEST` | Create a minimal course that passes its checks, with GitHub Actions workflows for checks and student delivery | `--id`, `--name`, `--no-workflows`, `--publish`, `--owner` |
| `course add ID` | Add a module folder with a `module.yaml` and list it in `course.yaml` | `--after ID`, `--title`, `--duration` |
| `course info` | Show modules in order, minutes per module and in total, prerequisites, exercises and decks | `--format json` |
| `course check` | Static checks; never runs course code | `--module ID`, `--changed [REF]`, `--warnings-as-errors`, `--format json` |
| `course test` | Run examples and assess every reference solution with the course's Python | `--module`, `--example`, `--exercise`, `--jobs N`, `--keep-workspace`, `--format json` |
| `course build` | Build Slidev decks into `dist/presentations/` | `--deck ID`, `--visual`, `--format json` |
| `course export` | Make slide PDFs and the student archive, or sync a student repository | `--kind all\|student\|slides`, `--dry-run`, `--to DIR`, `--format json` |
| `course publish` | Create the authoring and student repositories with your `gh` CLI | `--owner`, `--author-repo`, `--student-repo`, `--student-private`, `--dry-run`, `--format json` |
| `course migrate --dry-run` | Report what an existing course needs to change; writes nothing | `--root`, `--format json` |
| `course explain RULE` | Explain a rule and how to fix it | `--all` |

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Passed; warnings allowed unless escalated |
| 1 | Course problems found |
| 2 | Invalid manifest or invocation, an unknown selection, or a refused step |
| 3 | A missing tool or another infrastructure failure |

The guide pages explain each command in depth: [running course
code](../guide/testing.md), [slides](../guide/slides.md), [student
material](../guide/distribution.md), [creating the
repositories](../guide/publishing.md) and [moving an existing
course](../guide/migrating.md). The JSON output is described in
[JSON output](json.md).
