# Running course code with `course test`

`course check` never runs course code. `course test` does: it runs the
examples each module declares and assesses every reference solution against
its exercise's tests, with the course's own Python.

```bash
course test                                  # everything
course test --module functions               # one module
course test --example functions/greeting     # one example, as module/id
course test --exercise functions/rectangle-area
course test --jobs 4                         # four cases at once; report order is unchanged
course test --keep-workspace                 # keep the folder of each failed case
course test --format json                    # one JSON document on stdout
```

## Trusted code only

`course test` runs the instructor's own code. Each case runs in a temporary
folder, as a child process with a small environment and a timeout. That keeps
runs tidy and repeatable, but it is **not a sandbox**: the code can read and
write anything your user account can. Do not use `course test` to run code
from students or anyone you do not trust.

## Preparing the Python environment

The tool never installs anything. Before running `course test`, prepare the
Python environment the course uses, with its dependencies from the root
`requirements.txt` or `pyproject.toml` and from each module's own
`requirements.txt`, and with pytest when the course has exercises or `pytest`
examples. All modules share that one environment. Without pytest there, `course test` exits with
code 3. The `course` tool itself does not need to be installed in that
environment.

By default the course Python is `python` on your `PATH`. Point
`python.command` in `course.yaml` at another one, for example a virtual
environment or a wrapper you have reviewed:

```yaml
python:
  requires: ">=3.12"              # optional; checked before anything runs
  command: [".venv/bin/python"]   # or ["uv", "run", "python"], ["py", "-3.12"]
```

`requires` accepts comma-separated clauses with `>=`, `>`, `<=`, `<`, `==`,
`!=` and `~=`, and `==3.12.*`. If the course Python cannot start, or its
version does not match, `course test` exits with code 3 and runs nothing.

## How an example runs

- The example's folder (such as `notes/`) and its declared `fixtures` are
  copied into a fresh temporary folder, keeping their paths relative to the
  module. The example runs there with that folder as its working directory,
  so it opens fixtures by module-relative paths like `data/scores.csv`.
- The example's own folder is first on the import path, so it can import a
  sibling file, as `python notes/example.py` would.
- `stdin` is sent as UTF-8, `args` are passed as command-line arguments, and
  output is read as UTF-8 with `\r\n` turned into `\n`. `stdout` and `stderr`
  must match exactly, including the final newline.
- Without `raises` or `exit_code`, an example must finish with exit code 0.
  `raises` names the uncaught exception class, such as `KeyError`; a base
  class such as `LookupError`, or the full name `builtins.KeyError`, also
  matches. Calling `sys.exit(3)` is an exit code, not an exception.
- `timeout` is in seconds and defaults to 10. A run past it is stopped, with
  its child processes where the platform allows, and reported as PY004.
- Each stream keeps its first 1 MiB; longer output is cut and the report
  says so.
- An example with `execute: false` is skipped. One with `syntax_error: true`
  is never run; instead the course Python compiles it and PY005 is reported
  if it parses.

The child process gets only the environment variables a program needs to
start (such as `PATH`, `HOME`, `TEMP`, locale and virtual environment
settings), never the rest of yours, so tokens in your shell do not reach
course code.

## pytest examples

A `pytest` example runs pytest in a copy of its folder, with that folder as
the working directory. Every test must pass, or exactly `expect_failures`
must fail. A test file that cannot be imported, or a folder with no tests,
always fails. `timeout` defaults to 60 seconds here.

## How an exercise is assessed

Starters are never run or tested; `course check` only checks that they exist
and parse. A starter declared `syntax_error: true` is compiled with the course
Python, and PY005 is reported if it parses. Each declared solution is assessed on its own, in a fresh
temporary folder, so one passing alternative never hides a failing one:

1. The module's whole `solutions/` folder, or `solution.zip`, is copied into
   the workspace, so a solution can import a helper next to it.
2. The exercise's `tests` are copied in, keeping their module-relative paths.
3. pytest runs those tests in the course Python with the `candidate` fixture
   pointing at this solution. It passes when at least one test ran and none
   failed. The whole run has 60 seconds.

pytest runs with a configuration of its own, so settings in the course's
`pytest.ini` or `pyproject.toml` do not apply, and nothing is cached.

### AST rules

An exercise's `ast` rules are checked against every Python file of each
solution, alongside the tests: a solution that passes its tests can still
break a rule, and the report shows both. Each rule takes one predicate and an
optional `scope`, the function or class it applies to (`Shape.area` for a
method):

```yaml
ast:
  - require: For                 # an AST node type, as in Python's ast module
    scope: total
    message: Use a for loop.
  - forbid_call: sum             # also require_call, with dotted names such as os.path.join
    scope: total
    message: Add the numbers yourself instead of calling sum().
  - require_def: average         # a function or class, at any depth
    message: Write an average function.
  - require_import: statistics   # import statistics, or from statistics import ...
    message: Use the statistics module.
```

A rule whose scope is missing, or defined more than once, is reported as such.
Call rules match the name written at the call site, not what it refers to
when the program runs, so tests stay the real check of correctness.

### The `candidate` fixture

Tests ask for the solution through the fixture instead of importing a path:

```python
def test_area(candidate):
    module = candidate.load()  # imports the solution file
    assert module.rectangle_area(3, 4) == 12


def test_prints(candidate):
    result = candidate.run(stdin="Ada\n", args=["--loud"])
    assert result.stdout == "Name? Hello, Ada!\n"
    assert result.returncode == 0
```

| Member | Gives |
| --- | --- |
| `candidate.load()` | The solution file imported as a fresh module on each call |
| `candidate.load("name")` | A module or package by name, for folder solutions |
| `candidate.run(file=None, *, stdin=None, args=(), timeout=None)` | Runs the solution as a program; returns `returncode`, `stdout` and `stderr`, with `\r\n` turned into `\n` |
| `candidate.path` | Where the staged solution is |
| `candidate.name` | The solution's path in `module.yaml` |

### Folder exercises

When the starter and solutions are folders, such as a package with a
`main.py`, the solution folder is the working directory and first on the
import path, so tests may import the package by name. `candidate.run()` runs
`main.py` in it, or the file you name:

```python
from library_app.catalogue import Catalogue


def test_main_prints_count(candidate):
    assert candidate.run("main.py").stdout == "1\n"
```

Tests kept inside a starter folder belong to students and are not run.

### Test-writing exercises

In a `mode: write-tests` exercise each solution is a test file. It runs with
pytest next to a copy of the `target`, so it can `import` the target by its
file name. It passes when at least one test ran and every test passed. The
`candidate` fixture is not used.

## Reading the results

| Rule | Means |
| --- | --- |
| EX002 | A reference solution fails its tests, or no tests ran |
| EX003 | The module's solution storage is unusable or unsafe; its exercises are not run |
| PY001 | The file does not parse |
| PY002 | Output, exit code, exception or pytest failure count differs from the declaration |
| PY003 | A solution breaks one of the exercise's AST rules |
| PY004 | The run timed out |
| PY005 | A file declared `syntax_error: true` parses |

`--keep-workspace` keeps the temporary folder of each failed case and prints
its path, so you can rerun it by hand. Folders of passing cases are always
removed.
