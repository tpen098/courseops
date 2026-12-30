"""Orchestrate ``course test``: select cases, run them in workspaces, report diagnostics."""

from __future__ import annotations

import shutil
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from ..adapters.python.assessment import assess_solution, run_pytest_example
from ..adapters.python.examples import Problem, check_intended_syntax_error, run_example
from ..adapters.python.interpreter import (
    Interpreter,
    InterpreterError,
    RequiresError,
    select_interpreter,
)
from ..checks.exercises import check_exercises
from ..checks.registry import diagnostic
from ..checks.runner import CheckOptions, module_config_issues, open_course
from ..discovery.inventory import Course, Module
from ..models.result import Result
from ..storage.solutions import StorageError, open_solutions

# Missing or escaping files make a case impossible to run; static checks report them.
_BLOCKING = frozenset({"EX001", "ST006", "AS001"})


@dataclass(frozen=True)
class TestOptions:
    root: Path | None = None
    modules: tuple[str, ...] = ()
    examples: tuple[str, ...] = ()  # qualified IDs such as "functions/greeting"
    exercises: tuple[str, ...] = ()
    jobs: int = 1
    keep_workspace: bool = False


@dataclass
class Case:
    kind: str  # "example" or "exercise"
    module: Module
    item: str
    path: str  # root-relative file the diagnostics point at
    run: Callable[[Path], list[Problem]] | None  # None: skipped
    candidate: str | None = None  # the solution, for exercises
    pytest: bool = False  # needs pytest in the course Python
    skip_reason: str | None = None
    problems: list[Problem] = field(default_factory=list)
    workspace: str | None = None

    @property
    def label(self) -> str:
        name = f"{self.module.id}/{self.item}"
        return f"{name} [{self.candidate}]" if self.candidate else name

    @property
    def status(self) -> str:
        if self.run is None:
            return "skipped"
        return "failed" if self.problems else "passed"


def _example_cases(course: Course, module: Module, interpreter: Interpreter) -> list[Case]:
    cases = []
    base = course.root / module.path
    for example in module.manifest.examples if module.manifest else []:
        if example.pytest is not None:
            path = f"{module.path}/{example.pytest}"
            run = _workspace_bound(run_pytest_example, interpreter, base, example)
            cases.append(Case("example", module, example.id, path, run, pytest=True))
            continue
        assert example.file is not None
        path = f"{module.path}/{example.file}"
        if example.syntax_error:
            run = _bind(check_intended_syntax_error, interpreter, base / example.file, base)
            cases.append(Case("example", module, example.id, path, run))
        elif not example.execute:
            case = Case("example", module, example.id, path, None)
            case.skip_reason = "execute: false"
            cases.append(case)
        else:
            run = _workspace_bound(run_example, interpreter, base, example)
            cases.append(Case("example", module, example.id, path, run))
    return cases


def _exercise_cases(course: Course, module: Module, interpreter: Interpreter) -> list[Case]:
    cases = []
    base = course.root / module.path
    try:
        store = open_solutions(base)
    except StorageError:
        store = None  # reported as EX003
    for exercise in module.manifest.exercises if module.manifest else []:
        if exercise.syntax_error and (base / exercise.starter).is_file():
            run = _bind(check_intended_syntax_error, interpreter, base / exercise.starter, base)
            path = f"{module.path}/{exercise.starter}"
            cases.append(Case("exercise", module, exercise.id, path, run, exercise.starter))
        for solution in exercise.solutions:
            path = f"{module.path}/{solution}"
            if store is None:
                run = None
            else:
                run = _workspace_bound(
                    assess_solution, interpreter, base, store, exercise, solution
                )
            case = Case("exercise", module, exercise.id, path, run, candidate=solution, pytest=True)
            if store is None:
                case.skip_reason = "solution storage is unusable"
            cases.append(case)
    return cases


def _bind(function, *args) -> Callable[[Path], list[Problem]]:
    return lambda _workspace: function(*args)


def _workspace_bound(function, *args) -> Callable[[Path], list[Problem]]:
    return lambda workspace: function(*args, workspace)


def _select(cases: list[Case], options: TestOptions) -> list[Case]:
    wanted = {"example": set(options.examples), "exercise": set(options.exercises)}
    if not options.examples and not options.exercises:
        return cases
    return [c for c in cases if f"{c.module.id}/{c.item}" in wanted[c.kind]]


def _unknown(course: Course, options: TestOptions) -> list[str]:
    known: dict[str, set[str]] = {"example": set(), "exercise": set()}
    for module in course.modules:
        if module.manifest is None:
            continue
        known["example"].update(f"{module.id}/{e.id}" for e in module.manifest.examples)
        known["exercise"].update(f"{module.id}/{e.id}" for e in module.manifest.exercises)
    unknown = [f"example {i}" for i in options.examples if i not in known["example"]]
    unknown += [f"exercise {i}" for i in options.exercises if i not in known["exercise"]]
    return unknown


def _execute(case: Case, keep: bool) -> None:
    if case.run is None:
        return
    case_dir = Path(tempfile.mkdtemp(prefix="course-test-"))
    workspace = case_dir / "workspace"
    workspace.mkdir()
    try:
        case.problems = case.run(workspace)
    except OSError as error:
        case.problems = [Problem("EX001", f"could not stage the case: {error}")]
    finally:
        if case.problems and keep:
            case.workspace = str(workspace)
        else:
            shutil.rmtree(case_dir, ignore_errors=True)


def build_cases(course: Course, modules: list[str], interpreter: Interpreter) -> list[Case]:
    cases: list[Case] = []
    for module in course.modules:
        if module.id in modules and module.manifest is not None:
            cases += _example_cases(course, module, interpreter)
            cases += _exercise_cases(course, module, interpreter)
    return cases


def run_test(options: TestOptions) -> Result:
    """Run the selected examples and solutions with the course's Python."""
    started = time.perf_counter()
    result = Result("test")
    course = open_course(result, CheckOptions(root=options.root, modules=options.modules))
    if course is not None:
        _run(course, options, result)
    result.sort()
    result.duration_ms = round((time.perf_counter() - started) * 1000)
    return result


def _run(course: Course, options: TestOptions, result: Result) -> None:
    unknown = _unknown(course, options)
    if unknown:
        result.invalid = f"unknown {', '.join(unknown)}"
        return
    selected = set(result.modules)
    chosen = (*options.examples, *options.exercises)
    if chosen:
        selected &= {i.split("/", 1)[0] for i in chosen}
    result.modules = [m for m in course.manifest.modules if m in selected]
    result.diagnostics = [d for d in module_config_issues(course) if d.module in selected]
    if result.diagnostics:
        return
    python = course.manifest.python
    try:
        interpreter = select_interpreter(python.command, python.requires, course.root)
    except RequiresError as error:
        result.invalid = str(error)
        return
    except InterpreterError as error:
        result.tooling = str(error)
        return

    cases = _select(build_cases(course, result.modules, interpreter), options)
    keys = {(c.module.id, c.item) for c in cases}
    storage = {c.module.id for c in cases if c.kind == "exercise"}
    static = [
        d
        for d in check_exercises(course)
        if (d.module, d.item) in keys or (d.rule == "EX003" and d.module in storage)
    ]
    result.diagnostics.extend(static)
    blocked = {(d.module, d.item) for d in static if d.rule in _BLOCKING}
    for case in cases:
        if (case.module.id, case.item) in blocked:
            case.run, case.skip_reason = None, "declared files are missing"
    runnable = [c for c in cases if c.run is not None]
    if any(c.pytest for c in runnable) and not interpreter.has_pytest:
        result.tooling = (
            f"pytest is not installed in the course Python ({interpreter.executable}); "
            "install it there to assess exercises and run pytest examples"
        )
        return

    with ThreadPoolExecutor(max_workers=max(options.jobs, 1)) as pool:
        list(pool.map(lambda c: _execute(c, options.keep_workspace), runnable))

    for case in cases:
        for problem in case.problems:
            suggestion = f"workspace kept at {case.workspace}" if case.workspace else None
            result.diagnostics.append(
                diagnostic(
                    problem.rule,
                    f"{case.kind} '{case.label}': {problem.message}",
                    path=case.path,
                    module=case.module.id,
                    item=case.item,
                    suggestion=suggestion,
                )
            )
    result.data = {
        "python": {"command": list(interpreter.command), "version": interpreter.version_text},
        "cases": [
            {
                "kind": case.kind,
                "module": case.module.id,
                "id": case.item,
                "candidate": case.candidate,
                "status": case.status,
                "rules": sorted({p.rule for p in case.problems}),
                "skip_reason": case.skip_reason,
                "workspace": case.workspace,
            }
            for case in cases
        ],
    }
