# Configuration

A course has one `course.yaml` at its root and one `module.yaml` in each
module folder. Both are strict: unknown keys, repeated keys and wrong types
are errors (CF001), and so is a schema version other than 1. Text values that
look like numbers or dates, such as `release: "1.0"`, need quotes.

Paths in `course.yaml` are relative to the course root; paths in a
`module.yaml` are relative to that module's folder. Absolute paths, `..` and
backslashes are rejected, and nothing may resolve outside the course through a
symbolic link (ST006).

## Layout

```text
my-course/
├── course.yaml
├── README.md
└── modules/
    ├── 01-introduction/
    │   ├── module.yaml
    │   ├── notes/        explanations and example programs
    │   ├── exercises/    student starter files
    │   ├── solutions/    reference solutions, or a solution.zip instead
    │   ├── tests/        exercise tests, private unless marked public
    │   ├── assets/       images and data
    │   └── requirements.txt  packages only this module needs, optional
    └── 02-functions/
        └── module.yaml
```

A module folder may start with a number and `-` or `_`. The module ID is the
folder name without it: `01-introduction`, `01_introduction` and
`introduction` are all `introduction`. Manifests and commands use IDs. The
order in `course.yaml` is what counts; `course check` warns when the numbers
disagree with it (ST005), and two folders with the same ID are an error
(ST004).

## course.yaml

```yaml
version: 1

course:
  id: python-fundamentals
  name: Python Fundamentals
  description: An introduction to Python programming
  language: python
  release: "1.0.0"

modules:
  - introduction
  - functions

python:
  requires: ">=3.12"
  command: ["python"]

presentations:
  engine: slidev
  directory: slides
  decks:
    - id: foundations
      file: foundations.md
      modules: [introduction, functions]

checks:
  warnings_as_errors: false
  ignore:
    - rule: AS002
      path: modules/introduction/assets/
      reason: Loaded by the examples at run time.

distribution:
  include_root: [README.md, pyproject.toml]
  include_public_tests: false
  include_pdfs: true
  solutions: none
  student_repo: owner/python-fundamentals
```

| Key | Required | Meaning |
| --- | --- | --- |
| `version` | Yes | Schema version, always `1` |
| `course.id` | Yes | Lowercase ID with hyphens, used in file names |
| `course.name` | Yes | Display name |
| `course.description` | No | One-line description |
| `course.language` | Yes | `python` |
| `course.release` | No | Release label for exported files, quoted |
| `modules` | Yes | Module IDs in teaching order, at least one, no repeats |
| `python.requires` | No | Python version the course needs, such as `">=3.12"` |
| `python.command` | No | Interpreter command, default `["python"]`; for example `["uv", "run", "python"]` |
| `presentations` | No | Slidev decks: `engine: slidev`, `directory` (default `slides`), `with_clicks` (default `false`: a PDF page for every click step) and `decks`, each with an `id`, a `file` in the directory, the `modules` it covers and an optional `with_clicks` of its own |
| `checks.warnings_as_errors` | No | Fail on warnings, like `--warnings-as-errors` |
| `checks.ignore` | No | Suppressions, see below |
| `distribution` | No | What students receive: extra root files, public tests, slide PDFs, `solutions: none` or `zip`, and the student repository as `owner/name` |

## module.yaml

```yaml
title: Functions
duration: 120

prerequisites: [introduction]

objectives:
  - Define functions.
  - Return values from functions.

examples:
  - id: greeting
    file: notes/greeting.py
    stdin: "Ada\n"
    stdout: "Hello, Ada!\n"
  - id: division-error
    file: notes/division_error.py
    raises: ZeroDivisionError
  - id: fragment
    file: notes/fragment.py
    execute: false
  - id: missing-colon
    file: notes/missing_colon.py
    syntax_error: true
  - id: parametrize-demo
    pytest: notes/parametrize/
  - id: failing-test-demo
    pytest: notes/failing_test/
    expect_failures: 1

exercises:
  - id: rectangle-area
    starter: exercises/rectangle_area.py
    solutions:
      - solutions/rectangle_area.py
      - solutions/rectangle_area_v2.py
    tests:
      - tests/test_rectangle_area.py
    public_tests: false
    ast:
      - require: For
        scope: area
        message: Use a for loop.
  - id: fix-the-prints
    starter: exercises/fix_the_prints.py
    syntax_error: true
    solutions: [solutions/fix_the_prints.py]
    tests: [tests/test_fix_the_prints.py]
  - id: library-app
    starter: exercises/library_app/
    solutions: [solutions/library_app/]
    tests: [tests/library_app/]
  - id: test-the-validator
    mode: write-tests
    starter: exercises/test_validator.py
    target: exercises/validator.py
    solutions: [solutions/test_validator.py]
```

| Key | Required | Meaning |
| --- | --- | --- |
| `title` | Yes | Module title |
| `duration` | Yes | Planned whole minutes, above zero |
| `prerequisites` | No | Module IDs that must come earlier in `course.yaml` |
| `objectives` | No | What students learn; a module without any gets a warning (CR001) |
| `examples` | No | Programs in the notes, see below |
| `exercises` | No | Exercises, see below |

### Examples

An example has an `id` and exactly one of `file` (a Python file) or `pytest`
(a folder of tests).

| Key | Meaning |
| --- | --- |
| `stdin`, `args` | Input and command-line arguments |
| `stdout`, `stderr` | Exact expected output |
| `exit_code` | Expected exit code, default 0 |
| `raises` | Expected uncaught exception class, such as `ZeroDivisionError` |
| `execute: false` | Illustrative code that is never run; it must still parse |
| `syntax_error: true` | The file does not parse on purpose; never run. `course check` reports PY005 if it parses. Use this, not `raises: SyntaxError` |
| `timeout` | Seconds before a run is stopped (default 10) |
| `fixtures` | Module files a run needs, such as sample data |
| `expect_failures` | For `pytest` examples: exactly this many tests fail |

A `pytest` example takes only `expect_failures`, `timeout` and `fixtures`.

### Exercises

| Key | Meaning |
| --- | --- |
| `starter` | What students start from: a file or a folder |
| `solutions` | One or more reference solutions; every one must pass the tests |
| `tests` | Test files or folders, private unless `public_tests: true` |
| `mode` | `implement` (default) or `write-tests`, where students write the tests: give a `target` and test-file solutions, and no `tests` |
| `syntax_error: true` | The starter does not parse on purpose; solutions always must |
| `ast` | Structural rules, each with one of `require` or `forbid` (an AST node type such as `For`), `require_def`, `require_import`, `require_call` or `forbid_call`, plus an optional `scope` and a `message` |

The starter and solutions of one exercise are either all files or all
folders. Solutions can live in `solutions/` or in a `solution.zip` whose
entries are relative to `solutions/`, not both: the manifest path
`solutions/rectangle_area.py` is the archive entry `rectangle_area.py`, and a
folder solution such as `solutions/library_app/` is the folder `library_app/`
in the archive. Build the archive from inside the folder:

```bash
cd modules/functions/solutions && zip -r ../solution.zip . && cd .. && rm -r solutions
```

`course check` reports EX003, which cannot be suppressed, for a module with
both forms and for an archive that is not safe to unpack: entries with
absolute or `..` paths, symbolic links, duplicate names (ignoring case),
encryption, more than 2000 entries, an entry over 16 MiB or one that expands
more than 100 times, more than 64 MiB in total, or files kept under an extra
`solution/` folder. Nothing is ever extracted outside a temporary folder, and
the archive itself is never changed.

## Suppressions

A warning or error can be suppressed for one rule and one path, with a reason:

```yaml
checks:
  ignore:
    - rule: CR001
      path: modules/review/
      reason: The review module repeats earlier objectives.
```

A path ending in `/` covers everything under that folder and nothing beside
it. Reports list every suppressed diagnostic and how often each entry
matched. Invalid manifests (CF001), invalid suppressions (CF002) and paths
outside the course (ST006) cannot be suppressed.

Run `course explain <RULE>` for any rule ID to see what it means, how to fix
it and an example.
