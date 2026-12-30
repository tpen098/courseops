"""Run a declared example and compare what happened with what module.yaml expects."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ...config.manifest import Example
from ...execution.process import ProcessResult, child_environment, run_process
from .interpreter import Interpreter

DEFAULT_TIMEOUT = 10.0
_RESULT_ENV = "COURSE_RESULT_FILE"
_SHOWN = 200

# Runs the example as __main__ and records how it ended, so an expected exception is
# matched by its class rather than by searching the traceback text.
WRAPPER = r"""
import json, os, runpy, sys, traceback
_result = os.environ.pop("COURSE_RESULT_FILE")
_script = os.path.abspath(sys.argv[1])
sys.argv = sys.argv[1:]
sys.path[0] = os.path.dirname(_script)

def _record(**data):
    with open(_result, "w", encoding="utf-8") as handle:
        json.dump(data, handle)

try:
    with open(_script, "rb") as handle:
        compile(handle.read(), _script, "exec", dont_inherit=True)
except SyntaxError as error:
    _record(outcome="syntax", message=f"{type(error).__name__}: {error.msg}", line=error.lineno)
    traceback.print_exception(error, limit=0)
    raise SystemExit(1)
try:
    runpy.run_path(_script, run_name="__main__")
except SystemExit as error:
    code = error.code
    _record(outcome="exit", code=code if isinstance(code, int) else (0 if code is None else 1))
    raise
except BaseException as error:
    kind = type(error)
    _record(
        outcome="exception",
        name=kind.__name__,
        qualified=f"{kind.__module__}.{kind.__qualname__}",
        bases=[base.__name__ for base in kind.__mro__],
        message=str(error)[:500],
    )
    tb = error.__traceback__
    while tb is not None and tb.tb_frame.f_code.co_filename != _script:
        tb = tb.tb_next
    traceback.print_exception(kind, error, tb or error.__traceback__)
    raise SystemExit(1)
else:
    _record(outcome="ok")
"""

_COMPILE = (
    "import sys\n"
    "with open(sys.argv[1], 'rb') as handle:\n"
    "    compile(handle.read(), sys.argv[1], 'exec', dont_inherit=True)\n"
)


@dataclass(frozen=True)
class Problem:
    """One way a case did not behave as declared."""

    rule: str
    message: str


def _shown(text: str) -> str:
    return repr(text if len(text) <= _SHOWN else text[:_SHOWN] + "...")


def _stage(module_dir: Path, example: Example, workspace: Path) -> Path:
    """Copy the example's folder and declared fixtures, keeping module-relative paths."""
    assert example.file is not None
    relative = PurePosixPath(example.file)
    source = module_dir / relative
    target = workspace / relative
    if relative.parent != PurePosixPath("."):
        shutil.copytree(
            source.parent,
            target.parent,
            ignore=shutil.ignore_patterns("__pycache__", ".*"),
            dirs_exist_ok=True,
        )
    else:
        shutil.copy2(source, target)
    for fixture in example.fixtures:
        destination = workspace / fixture.rstrip("/")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if (module_dir / fixture).is_dir():
            shutil.copytree(module_dir / fixture, destination, dirs_exist_ok=True)
        else:
            shutil.copy2(module_dir / fixture, destination)
    return target


def _compare_stream(name: str, expected: str | None, actual: str, cut: bool) -> list[Problem]:
    if expected is None:
        return []
    expected = expected.replace("\r\n", "\n")
    if expected == actual:
        return []
    note = " (output was cut at the size limit)" if cut else ""
    return [Problem("PY002", f"{name} was {_shown(actual)}, expected {_shown(expected)}{note}")]


def judge(
    example: Example, process: ProcessResult, record: dict | None, timeout: float
) -> list[Problem]:
    """Compare one finished run with the example's declared expectations."""
    if process.timed_out:
        unit = "second" if timeout == 1 else "seconds"
        return [Problem("PY004", f"did not finish within {timeout:g} {unit}")]
    if record is not None and record.get("outcome") == "syntax":
        where = f" (line {record['line']})" if record.get("line") else ""
        return [Problem("PY001", f"does not parse: {record['message']}{where}")]
    code = process.returncode
    problems: list[Problem] = []
    raised = record if record is not None and record.get("outcome") == "exception" else None
    if example.raises is not None:
        if raised is None:
            problems.append(Problem("PY002", f"did not raise {example.raises}; exit code {code}"))
        elif example.raises not in (raised["name"], raised["qualified"], *raised["bases"]):
            problems.append(Problem("PY002", f"raised {raised['name']}, expected {example.raises}"))
    elif raised is not None:
        detail = f" {_shown(raised['message'])}" if raised["message"] else ""
        problems.append(Problem("PY002", f"raised {raised['name']}{detail}, expected no error"))
    expected_code = example.exit_code
    if expected_code is None and example.raises is None:
        expected_code = 0
    if expected_code is not None and code != expected_code and not (raised and not example.raises):
        why = "" if record is not None else " without a Python result (the interpreter crashed)"
        problems.append(Problem("PY002", f"exited with code {code}{why}, expected {expected_code}"))
    problems += _compare_stream("stdout", example.stdout, process.stdout, process.truncated)
    problems += _compare_stream("stderr", example.stderr, process.stderr, process.truncated)
    return problems


def run_example(
    interpreter: Interpreter, module_dir: Path, example: Example, workspace: Path
) -> list[Problem]:
    """Stage and run a file example in ``workspace``; return what did not match."""
    script = _stage(module_dir, example, workspace)
    record_path = workspace.parent / f"{workspace.name}.result.json"
    timeout = example.timeout or DEFAULT_TIMEOUT
    try:
        process = run_process(
            [*interpreter.command, "-c", WRAPPER, str(script), *example.args],
            cwd=workspace,
            timeout=timeout,
            stdin=example.stdin,
            env=child_environment({_RESULT_ENV: str(record_path)}),
        )
        record = json.loads(record_path.read_text("utf-8")) if record_path.exists() else None
    finally:
        record_path.unlink(missing_ok=True)
    return judge(example, process, record, timeout)


def check_intended_syntax_error(interpreter: Interpreter, path: Path, cwd: Path) -> list[Problem]:
    """A file declared ``syntax_error: true`` must not compile with the course Python."""
    process = run_process(
        [*interpreter.command, "-c", _COMPILE, str(path)], cwd=cwd, timeout=DEFAULT_TIMEOUT
    )
    if process.returncode == 0:
        return [Problem("PY005", "is declared 'syntax_error: true' but parses")]
    return []
