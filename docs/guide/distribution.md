# Student material with `course export`

`course export` turns the authoring repository into what students receive. It
is allowlist-only: a file ships only when a rule below names it, so a file you
forget about stays out.

```bash
course export                    # slide PDFs and the student archive
course export --kind slides      # slide PDFs only
course export --kind student     # the student archive, with PDFs if include_pdfs is on
course export --dry-run          # list what would ship; write nothing
```

## What students receive

- `README.md`, and each file or folder listed in `distribution.include_root`,
  such as `pyproject.toml` or `requirements.txt`.
- Each declared module's `notes/`, `exercises/` and `assets/` folders, and
  its own `requirements.txt` when it has one, for packages only that module
  needs.
- An exercise's tests, only when the exercise sets `public_tests: true` and
  the course sets `distribution.include_public_tests: true`.
- `CONTENTS.md`, generated: course name, modules in order, minutes and
  objectives.
- `slides/<deck>.pdf`, freshly exported, when the course has decks and
  `distribution.include_pdfs` is on (the default).
- With `distribution.solutions: zip`, one `solution.zip` per module that has
  solutions, built from the declared solutions whether you keep them in a
  folder or a ZIP. Other files in the solutions ship with them when they are
  not Python, such as the data a solution reads; undeclared Python files, such
  as drafts, stay out. It discourages browsing; it is not a security measure.
  Every export says when solutions ship.

The root `README.md` is the students' own README, so it may link to the
generated files: `course check` accepts links to `CONTENTS.md`, to
`slides/<deck>.pdf` for each declared deck when PDFs ship, and to a module's
`solution.zip` when solutions ship.

## What never ships

Slide sources, the `solutions/` folder and any stored `solution.zip`, private
tests, `course.yaml` and every `module.yaml`, `dist/`, Git data, hidden files,
environment files, key files (`*.pem`, `*.key`, `id_rsa`), caches, virtual
environments, `node_modules`, logs, earlier export archives and symbolic
links. `include_root` cannot name manifests, modules, slides, `dist/` or
`solutions/`.

A file of that kind inside `notes/`, `exercises/` or `assets/` is left out and
reported as a warning (DS002). Anything else in those folders ships, so keep
instructor-only notes elsewhere, and review the `--dry-run` list.

## What it writes

```text
dist/
├── presentations/<deck>.pdf
├── archives/<course-id>-<release>-student.zip
└── reports/export-manifest.json
```

The archive holds one folder named after the course ID. The same inputs give
byte-identical archives: entries are sorted and carry a fixed date and mode.
The export manifest lists every file with its size and SHA-256, and says
whether solutions ship. Files are written next to their target and moved into
place, and nothing else in `dist/` is touched.

Before writing, the export runs the static checks and stops on any error. It
does not run `course test`; run it first in CI. With slides, a missing Slidev
or a deck that fails stops the archive rather than shipping it without PDFs.

## Syncing a student repository

A course is usually delivered through two repositories: a private one with
everything, and a public one that students clone. `--to` writes the student
export, PDFs included, into a checkout of the public one instead of writing an
archive:

```bash
course export --to ../my-course              # sync
course export --to ../my-course --dry-run    # show what would change
```

The sync writes new and changed files, removes files that an earlier sync
wrote and that are no longer exported, and leaves every other file alone, such
as the student repository's own `LICENSE`. It records what it wrote in
`.course-sync.json` in the target. It refuses a target inside the authoring
repository, never writes through a symbolic link or into `.git`, and never
commits or pushes.

## Delivery in CI

`course init` writes two GitHub Actions workflows (skip them with
`--no-workflows`):

- `checks.yml`: on every pull request, `course check`, then `course test`
  after installing pytest, the root `requirements.txt` and each module's own.
- `delivery.yml`: on every push to `main`, export the PDFs, run
  `course export --to` against a checkout of `distribution.student_repo`, and
  open a pull request in the student repository. A pull request that changes
  only PDFs merges itself; any other change waits for your review. Set
  `AUTO_MERGE_PDFS: "false"` in the workflow to review every delivery.

Courses without presentations skip the Node and PDF steps, so adding slides
later needs no workflow change. A course with slides needs a
`slides/package-lock.json`, because the workflow runs `npm ci`.

The delivery workflow needs a repository secret, `STUDENT_REPO_TOKEN`: a
fine-grained personal access token with read and write access to contents and
pull requests on the student repository. Create it in the authoring
repository's Settings under Secrets and variables, Actions. The toolkit never
stores a token.
