# Contributing

Thanks for helping. This repository holds courseops, its documentation, its
tests and its fixture courses.

## Set up

You need [uv](https://docs.astral.sh/uv/). It installs a suitable Python if
needed.

```bash
uv sync
uv run pytest
uv run ruff check
uv run ruff format --check
uv run course --version
uv sync --group docs && uv run mkdocs serve   # the documentation site
```

## Rule reference

`docs/reference/rules.md` is generated from the rule registry. After changing a
rule, run `uv run course explain --all > docs/reference/rules.md`; a test fails
until it matches.

## Pull requests

- One feature per pull request, complete and reviewable on its own.
- Each commit is one self-explanatory step, so the history shows how the change
  was built.
- Every pull request adds its own tests and documentation and grows the shared
  fixtures in `tests/fixtures/` rather than creating new ad hoc ones.
- CI must pass before merging. Do not force-push a branch under review.
- Fill in the pull request template: summary, changes, notes, verification.

## Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/):

```text
<type>(<optional scope>): <imperative summary>
```

Types: `feat`, `fix`, `docs`, `test`, `refactor`, `build`, `ci`, `chore`.
Scopes, when useful, are component names such as `config`, `checks` or
`storage`. Keep the summary under 72 characters.

Branch names follow the same types: `feat/config-models`, `docs/readme`.

## Rules that do not bend

Changing one needs the maintainer's agreement first.

- Static checks never execute course code.
- Configuration errors and path containment errors cannot be suppressed.
- Rule IDs are permanent once released. Never reuse or renumber one.
- Never relax the schema or artifact safety to make an existing course pass.
- Never rename, migrate or modify an existing course automatically.
- No dependency on AI services, hosted services or paid subscriptions.
- Add a runtime dependency only in the pull request that first needs it, and
  keep presentation and execution tooling in optional extras.

## Code layout

| Package | Owns | Must not |
| --- | --- | --- |
| `cli` | Typer commands, option parsing, exit codes | Hold domain logic or format reports itself |
| `config` | Safe YAML loading and the manifest models | Touch the file system beyond reading manifests |
| `models` | Diagnostic and result records | Import any other package |
| `discovery` | Finding the course root, path containment, the course inventory | Execute anything |
| `checks` | Static rules returning diagnostics | Execute course code |
| `execution` | Subprocesses, environment filtering, timeouts | Know about courses or rules |
| `adapters` | Python and Slidev specifics | Import `cli` |
| `storage` | One logical solutions namespace over a folder or a ZIP | Extract outside a staging folder |
| `distribution` | Allowlist selection and packaging of student material | Walk the repository without the allowlist |
| `testing` | Selecting and running `course test` cases, workspaces, parallel jobs | Run anything except through `execution` and `adapters` |
| `reporting` | Terminal and JSON output, result status | Decide which checks run |
| `scaffolding` | Generating new courses and modules | Overwrite an existing path |

Nothing imports `cli`, `models` imports nothing else from the package, and
`checks` never imports `execution`. Optional tooling such as pytest, Playwright
or Node is imported lazily where it is needed.

Execution is for trusted instructor code only. Temporary folders, environment
filtering, subprocesses and timeouts are not a sandbox.

## Tests

- Unit tests for pure logic; fixture integration tests for whole courses; CLI
  subprocess tests for exit codes and JSON output.
- Each published behavior needs a representative fixture or end-to-end test.
  Coverage percentage alone is not the goal.
- JSON snapshots are contract tests: stable ordering, no timestamps or
  durations in comparisons.

## Releasing

The Release workflow publishes to PyPI when a GitHub release is published. It
builds the commit the tag points at and stops if the tag does not match the
version in `pyproject.toml`, so the order matters:

1. Merge a pull request that sets the new version (`uv version X.Y.Z`, which
   updates `pyproject.toml` and `uv.lock`) and wait for its CI to pass.
2. Check that `main` has the new version: `git pull && uv version --short`.
3. Publish a GitHub release with tag `vX.Y.Z`, targeting `main`.

If the release was created too early and the run stopped on the version
check, nothing was published. Move the tag to the bumped commit and run the
workflow by hand:

```bash
git fetch origin && git tag -f vX.Y.Z origin/main && git push -f origin vX.Y.Z
```

Then Actions → Release → Run workflow with tag `vX.Y.Z`.
