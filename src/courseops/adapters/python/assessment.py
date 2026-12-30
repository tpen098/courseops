"""Run pytest in the course Python: ``pytest`` examples and exercise assessment."""

from __future__ import annotations

import ast
import json
import shutil
import warnings
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from ...config.manifest import Example, Exercise
from ...execution.process import child_environment, run_process
from ...storage.solutions import SolutionStore
from .ast_rules import check_rules
from .examples import Problem
from .interpreter import Interpreter

EXERCISE_TIMEOUT = 60.0
PLUGIN = "course_candidate"
_PLUGIN_SOURCE = Path(__file__).with_name("candidate_plugin.py")
_NAMES_SHOWN = 5
_IGNORE = shutil.ignore_patterns("__pycache__", ".*")


@dataclass(frozen=True)
class PytestRun:
    returncode: int | None
    timed_out: bool
    tests: int = 0
    failed: int = 0  # failures and errors
    skipped: int = 0
    failing: list[str] = field(default_factory=list)  # "test_file.py::test_name: message"
    output: str = ""

    @property
    def summary(self) -> str:
        names = "; ".join(self.failing[:_NAMES_SHOWN])
        more = len(self.failing) - _NAMES_SHOWN
        if more > 0:
            names += f"; and {more} more"
        return names

    @property
    def tail(self) -> str:
        lines = [line for line in self.output.strip().splitlines() if line.strip()]
        return lines[-1] if lines else "no output"


def _read_junit(path: Path) -> tuple[int, int, int, list[str]]:
    try:
        root = ElementTree.parse(path).getroot()
    except (OSError, ElementTree.ParseError):
        return 0, 0, 0, []
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    tests = sum(int(s.get("tests", 0)) for s in suites)
    failed = sum(int(s.get("failures", 0)) + int(s.get("errors", 0)) for s in suites)
    skipped = sum(int(s.get("skipped", 0)) for s in suites)
    failing = []
    for case in root.iter("testcase"):
        for kind in ("failure", "error"):
            found = case.find(kind)
            if found is not None:
                where = f"{case.get('classname', '')}::{case.get('name', '')}".strip(":")
                message = (found.get("message") or kind).strip().splitlines()[0][:160]
                failing.append(f"{where}: {message}")
    return tests, failed, skipped, failing


def run_pytest(
    interpreter: Interpreter,
    targets: list[Path],
    *,
    cwd: Path,
    case_dir: Path,
    timeout: float,
    candidate: dict | None = None,
) -> PytestRun:
    """Run pytest with the candidate plugin and an empty configuration of its own."""
    plugin_dir = case_dir / "plugin"
    plugin_dir.mkdir(exist_ok=True)
    shutil.copyfile(_PLUGIN_SOURCE, plugin_dir / f"{PLUGIN}.py")
    config = case_dir / "pytest.ini"
    config.write_text("[pytest]\n", encoding="utf-8")
    junit = case_dir / "junit.xml"
    extra = {"PYTHONPATH": str(plugin_dir)}
    if candidate is not None:
        extra["COURSE_CANDIDATE"] = json.dumps(candidate)
    argv = [
        *interpreter.command,
        "-m",
        "pytest",
        "-c",
        str(config),
        "--rootdir",
        str(cwd),
        "-p",
        PLUGIN,
        "-p",
        "no:cacheprovider",
        "-q",
        "--no-header",
        "-rN",
        f"--junitxml={junit}",
        *map(str, targets),
    ]
    process = run_process(argv, cwd=cwd, timeout=timeout, env=child_environment(extra))
    if process.timed_out:
        return PytestRun(None, True, output=process.stdout)
    tests, failed, skipped, failing = _read_junit(junit)
    return PytestRun(
        process.returncode,
        False,
        tests,
        failed,
        skipped,
        failing,
        output=process.stdout + process.stderr,
    )


def _broken(run: PytestRun) -> str | None:
    """Explain a run that did not get as far as running tests."""
    if run.returncode == 5 or (run.returncode in (0, 1) and run.tests == 0):
        return "no tests were collected"
    if run.returncode not in (0, 1):
        detail = f": {run.summary}" if run.failing else f": {run.tail}"
        return f"pytest could not collect or run the tests (exit code {run.returncode}){detail}"
    return None


def _copy(source: Path, target: Path) -> None:
    if source.is_dir():
        shutil.copytree(source, target, ignore=_IGNORE, dirs_exist_ok=True)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def run_pytest_example(
    interpreter: Interpreter, module_dir: Path, example: Example, workspace: Path
) -> list[Problem]:
    """Run a ``pytest`` example: every test passes, or exactly ``expect_failures`` fail."""
    assert example.pytest is not None
    folder = workspace / example.pytest.rstrip("/")
    _copy(module_dir / example.pytest.rstrip("/"), folder)
    for fixture in example.fixtures:
        _copy(module_dir / fixture.rstrip("/"), workspace / fixture.rstrip("/"))
    timeout = example.timeout or EXERCISE_TIMEOUT
    run = run_pytest(interpreter, [folder], cwd=folder, case_dir=workspace.parent, timeout=timeout)
    if run.timed_out:
        return [Problem("PY004", f"did not finish within {timeout:g} seconds")]
    broken = _broken(run)
    if broken:
        return [Problem("PY002", broken)]
    expected = example.expect_failures or 0
    if run.failed != expected:
        names = f": {run.summary}" if run.failing else ""
        return [
            Problem(
                "PY002", f"{run.failed} of {run.tests} tests failed, expected {expected}{names}"
            )
        ]
    return []


def _stage_tests(module_dir: Path, exercise: Exercise, workspace: Path) -> list[Path]:
    targets = []
    for test in exercise.tests:
        target = workspace / test.rstrip("/")
        _copy(module_dir / test.rstrip("/"), target)
        targets.append(target)
    return targets


def assess_solution(
    interpreter: Interpreter,
    module_dir: Path,
    store: SolutionStore,
    exercise: Exercise,
    solution: str,
    workspace: Path,
) -> list[Problem]:
    """Run the exercise's tests against one reference solution in a fresh workspace."""
    store.stage_all(workspace / "solutions")
    staged = workspace / solution.rstrip("/")
    problems = _ast_problems(exercise, staged)
    if exercise.mode == "write-tests":
        return problems + _assess_test_solution(
            interpreter, module_dir, exercise, staged, workspace
        )
    kind = "folder" if staged.is_dir() else "file"
    candidate = {
        "path": str(staged),
        "kind": kind,
        "name": solution,
        "timeout": EXERCISE_TIMEOUT / 2,
    }
    targets = _stage_tests(module_dir, exercise, workspace)
    cwd = staged if kind == "folder" else staged.parent
    run = run_pytest(
        interpreter,
        targets,
        cwd=cwd,
        case_dir=workspace.parent,
        timeout=EXERCISE_TIMEOUT,
        candidate=candidate,
    )
    return problems + _judge_assessment(run)


def _ast_problems(exercise: Exercise, staged: Path) -> list[Problem]:
    """Check the exercise's AST rules against the staged solution's Python files."""
    if not exercise.ast:
        return []
    files = sorted(staged.rglob("*.py")) if staged.is_dir() else [staged]
    trees = {}
    for path in files:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                trees[path.as_posix()] = ast.parse(path.read_bytes(), str(path))
        except (SyntaxError, ValueError):
            return []  # the tests report a solution that does not parse
    return [Problem("PY003", v.message) for v in check_rules(list(exercise.ast), trees)]


def _assess_test_solution(
    interpreter: Interpreter, module_dir: Path, exercise: Exercise, staged: Path, workspace: Path
) -> list[Problem]:
    """A ``write-tests`` solution is a test file; it must pass against the target."""
    assert exercise.target is not None
    folder = workspace / "candidate"
    target = PurePosixPath(exercise.target.rstrip("/"))
    _copy(module_dir / target, folder / target.name)
    tests = folder / staged.name
    _copy(staged, tests)
    run = run_pytest(
        interpreter, [tests], cwd=folder, case_dir=workspace.parent, timeout=EXERCISE_TIMEOUT
    )
    return _judge_assessment(run, need_run=True)


def _judge_assessment(run: PytestRun, need_run: bool = False) -> list[Problem]:
    if run.timed_out:
        return [Problem("PY004", f"did not finish within {EXERCISE_TIMEOUT:g} seconds")]
    broken = _broken(run)
    if broken:
        return [Problem("EX002", broken)]
    if need_run and run.tests - run.skipped < 1:
        return [Problem("EX002", "no test ran; every test was skipped")]
    if run.failed:
        return [Problem("EX002", f"{run.failed} of {run.tests} tests failed: {run.summary}")]
    return []
