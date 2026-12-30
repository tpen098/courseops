# JSON output

Every command that takes `--format json` prints exactly one JSON document on
stdout, for scripts, CI and agents. Logs and progress go to stderr. The exit
code is the same as in human output.

```bash
course check --format json | jq '.counts'
```

## The envelope

| Key | Type | Meaning |
| --- | --- | --- |
| `schema_version` | integer | Version of this envelope, currently `1` |
| `command` | string | `info`, `check`, `test`, `build`, `export`, `publish` or `migrate` |
| `status` | string | `passed`, `failed` (exit 1) or `error` (exit 2 or 3) |
| `exit_code` | integer | 0, 1, 2 or 3, as below |
| `error` | string or null | Why the command could not run, for exit 2 and 3 |
| `course` | string or null | The course ID |
| `scope.modules` | list | Modules the run covered, in course order |
| `counts` | object | `error`, `warning`, `info` and `suppressed` diagnostics |
| `duration_ms` | integer | Run time; leave it out when comparing runs |
| `diagnostics` | list | Findings, sorted by module order, path, line, column and rule |
| `suppressions` | list | Each `checks.ignore` entry with `rule`, `path`, `reason` and how many findings it `matched` |
| `artifacts` | list | Reserved, always empty |
| `data` | object | Command-specific results, described below; absent when there are none |

Each diagnostic has `rule`, `severity` (`error`, `warning` or `info`),
`message`, `suggestion`, `path` (relative, with `/`), `line`, `column`,
`module`, `item` (an example, exercise or deck ID), `suppressed` and
`suppression_reason`. Fields that do not apply are `null`.
`course explain RULE` describes each rule; [rules.md](rules.md) lists them all.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Passed; warnings allowed unless escalated |
| 1 | Course problems found |
| 2 | Invalid manifest, invalid invocation, unknown selection, or a refused step |
| 3 | A missing tool or another infrastructure failure, such as no Python, Slidev, browser or `gh` |

When several apply, 3 wins over 2, and 2 over 1.

## `data` by command

| Command | `data` holds |
| --- | --- |
| `info` | `course`, `python`, `modules` (each with `id`, `folder`, `title`, `duration`, `prerequisites`, `objectives` and counts), `total_minutes`, `presentations`, `student_repo` |
| `test` | `python` (`version`, `command`) and `cases`, each with `kind`, `module`, `id`, `candidate`, `status` and `skip_reason` |
| `build` | `decks`, each with `id`, `kind`, `status` (`built`, `failed` or `skipped`), `output` and `bytes`, plus `slides` and `slides_with_problems` with `--visual`; or `skipped` when the course has no presentations |
| `export` | `kind`, `dry_run`, `decks`, `notices`; then `files` and `left_out` on a dry run, `archive`, `manifest` and `files` (with `sha256`) after writing, or `sync` (`target`, `write`, `remove`, `unchanged`) with `--to` |
| `publish` | `author_repo`, `student_repo`, `dry_run`, `steps`, `created`, `secret` |
| `migrate` | `modules`, `renames`, `manifests`, `repacks`, `translations`, `manual`, `deletions` |

Keys are only added within a schema version, never renamed or removed; see
[compatibility](compatibility.md).
