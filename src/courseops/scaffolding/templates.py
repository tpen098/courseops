"""Text of the files that ``course init`` and ``course add`` write."""

from __future__ import annotations

# The package course repositories install in CI.
TOOL_SOURCE = "courseops"

COURSE_YAML = """\
version: 1

course:
  id: {id}
  name: {name}
  language: python

modules:
  - introduction
"""

README = """\
# {name}

Course materials, checked with [courseops](https://tpen098.github.io/courseops/).

```bash
course check   # static checks; never runs course code
course test    # runs examples and assesses solutions with your Python
course info    # modules, order and minutes
```
"""

GITIGNORE = """\
__pycache__/
.venv/
dist/
"""

INTRODUCTION_YAML = """\
title: Introduction
duration: 60

objectives:
  - Run a first Python program.

examples:
  - id: hello
    file: notes/hello.py
    stdout: "Hello, world!\\n"
"""

INTRODUCTION_MD = """\
# Introduction

Run [hello.py](hello.py) to print a greeting.
"""

HELLO_PY = """\
print("Hello, world!")
"""

CHECKS_WORKFLOW = """\
name: Checks

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v7
      - name: Check the course
        run: uvx --from "{source}" course check
      - uses: actions/setup-python@v6
        with:
          python-version: "3.12"
      - name: Install the course's Python dependencies
        run: |
          python -m pip install pytest "{source}"
          for file in requirements.txt modules/*/requirements.txt; do
            if [ -f "$file" ]; then python -m pip install -r "$file"; fi
          done
      # course test runs the first python on PATH. uvx would put its own
      # environment first, without pytest or the course's packages.
      - name: Run examples and assess solutions
        run: course test
"""

MODULE_YAML = """\
title: {title}
duration: {duration}

objectives: []
"""

DELIVERY_WORKFLOW = """\
name: Delivery

# Exports the slide PDFs and the student files, syncs them into the student
# repository named by distribution.student_repo in course.yaml, and opens a
# pull request there. A pull request that changes only PDFs merges itself;
# any other change waits for review. Courses without presentations skip the
# Node and PDF steps.
#
# Needs a repository secret STUDENT_REPO_TOKEN: a fine-grained token with
# contents and pull requests read and write on the student repository.

on:
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: delivery
  cancel-in-progress: false

env:
  AUTO_MERGE_PDFS: "true"  # set to "false" to review every delivery

jobs:
  deliver:
    runs-on: ubuntu-latest
    # The course and the student repository sit side by side: course export
    # refuses a folder inside the course repository.
    defaults:
      run:
        working-directory: source
    steps:
      - uses: actions/checkout@v7
        with:
          path: source
      - uses: astral-sh/setup-uv@v7
      - name: Read the course
        id: course
        run: |
          uvx --from "{source}" course info --format json > "$RUNNER_TEMP/course.json"
          python3 - "$RUNNER_TEMP/course.json" >> "$GITHUB_OUTPUT" <<'PY'
          import json, sys
          data = json.load(open(sys.argv[1]))["data"]
          slides = data["presentations"]
          print(f"student_repo={{data['student_repo'] or ''}}")
          print(f"slides={{'true' if slides and slides['decks'] else 'false'}}")
          print(f"slides_dir={{slides['directory'] if slides else ''}}")
          PY
      - name: Require a student repository
        if: steps.course.outputs.student_repo == ''
        run: |
          echo "Set distribution.student_repo in course.yaml, for example owner/my-course."
          exit 1
      - uses: actions/setup-node@v5
        if: steps.course.outputs.slides == 'true'
        with:
          node-version: "22"
      - name: Install the slide tooling
        if: steps.course.outputs.slides == 'true'
        working-directory: source/${{{{ steps.course.outputs.slides_dir }}}}
        run: |
          npm ci
          npx playwright install --with-deps chromium
          sudo apt-get install -y --no-install-recommends qpdf
      - uses: actions/checkout@v7
        with:
          repository: ${{{{ steps.course.outputs.student_repo }}}}
          token: ${{{{ secrets.STUDENT_REPO_TOKEN }}}}
          path: student
      - name: Export and sync the student files
        run: uvx --from "{source}" course export --to ../student
      - name: Open the delivery pull request
        working-directory: student
        env:
          GH_TOKEN: ${{{{ secrets.STUDENT_REPO_TOKEN }}}}
        run: |
          set -euo pipefail
          git add -A
          if git diff --cached --quiet; then
            echo "The student repository is up to date."
            exit 0
          fi
          changed="$(git diff --cached --name-only)"
          base="$(git rev-parse --abbrev-ref HEAD)"
          branch="course-delivery/${{GITHUB_SHA:0:12}}"
          git switch -q -c "$branch"
          git -c user.name="github-actions[bot]" \\
            -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \\
            commit -q -m "Update student materials from ${{GITHUB_SHA:0:12}}"
          git push -q origin "$branch"
          url="$(gh pr create --base "$base" --head "$branch" \\
            --title "Update student materials" \\
            --body "Synced by course export from $GITHUB_REPOSITORY at $GITHUB_SHA.")"
          # No pipe into grep -q: it stops reading at the first match, and with
          # pipefail a long list then read as PDFs only.
          if [ "$AUTO_MERGE_PDFS" = "true" ] \\
            && ! grep -qvE '(\\.pdf|^\\.course-sync\\.json)$' <<< "$changed"; then
            gh pr merge "$url" --squash --delete-branch
            echo "Only PDFs changed: merged $url."
          else
            echo "Student files changed: $url waits for review."
          fi
"""
