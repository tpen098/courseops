"""Select the course's Python: the manifest's command prefix, checked against ``requires``."""

from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from ...execution.process import LaunchError, child_environment, run_process

_PROBE = (
    "import json, sys, importlib.util; "
    "print(json.dumps({'version': list(sys.version_info[:3]), 'executable': sys.executable, "
    "'pytest': importlib.util.find_spec('pytest') is not None}))"
)
_CLAUSE = re.compile(r"^\s*(~=|==|!=|<=|>=|<|>)\s*(\d+(?:\.\d+)*)(\.\*)?\s*$")


class InterpreterError(Exception):
    """The configured Python cannot be used: missing, broken, or the wrong version."""


class RequiresError(InterpreterError):
    """``python.requires`` in course.yaml is not a specifier this checker understands."""


@dataclass(frozen=True)
class Interpreter:
    command: tuple[str, ...]  # the prefix that starts Python, such as ("python",)
    version: tuple[int, int, int]
    executable: str
    has_pytest: bool

    @property
    def version_text(self) -> str:
        return ".".join(map(str, self.version))


def _parts(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def _compare(version: tuple[int, ...], operator: str, target: tuple[int, ...], star: bool) -> bool:
    if star or operator == "~=":
        length = len(target) if star else max(len(target) - 1, 1)
        prefix_match = version[:length] == target[:length]
        if operator == "==":
            return prefix_match
        if operator == "!=":
            return not prefix_match
        return prefix_match and version >= target  # ~=
    width = max(len(version), len(target))
    left = version + (0,) * (width - len(version))
    right = target + (0,) * (width - len(target))
    return {
        "==": left == right,
        "!=": left != right,
        "<=": left <= right,
        ">=": left >= right,
        "<": left < right,
        ">": left > right,
    }[operator]


def satisfies(version: tuple[int, ...], requires: str) -> bool:
    """Check a version against a specifier such as ``>=3.12,<3.15`` or ``==3.12.*``.

    Raises ValueError for a specifier this checker does not understand.
    """
    for clause in requires.split(","):
        match = _CLAUSE.match(clause)
        if match is None:
            raise ValueError(f"unsupported version specifier {clause.strip()!r}")
        operator, target, star = match.groups()
        if star and operator not in ("==", "!="):
            raise ValueError(f"'.*' works only with == and !=, not in {clause.strip()!r}")
        if not _compare(version, operator, _parts(target), bool(star)):
            return False
    return True


def select_interpreter(command: list[str], requires: str | None, cwd: Path) -> Interpreter:
    """Start the configured Python once to learn its version and whether pytest is there.

    A bare program name is looked up on ``PATH`` first, as a shell would. On
    Windows a child process otherwise prefers the parent's own folder.
    """
    shown = " ".join(command)
    found = shutil.which(command[0], path=child_environment().get("PATH", os.defpath))
    if found and not os.path.dirname(command[0]):
        command = [found, *command[1:]]
    try:
        result = run_process([*command, "-c", _PROBE], cwd=cwd, timeout=60, env=child_environment())
    except LaunchError as error:
        raise InterpreterError(f"the course Python '{shown}' is not available: {error}") from None
    if result.timed_out or result.returncode != 0:
        detail = result.stderr.strip().splitlines()[-1:] or ["no output"]
        raise InterpreterError(f"the course Python '{shown}' did not start: {detail[0]}")
    try:
        info = json.loads(result.stdout.strip().splitlines()[-1])
        version = tuple(info["version"])
    except (ValueError, KeyError, IndexError):
        raise InterpreterError(f"'{shown}' did not answer like a Python interpreter") from None
    interpreter = Interpreter(tuple(command), version, info["executable"], info["pytest"])
    if requires is not None:
        try:
            ok = satisfies(version, requires)
        except ValueError as error:
            raise RequiresError(f"python.requires: {error}") from None
        if not ok:
            raise InterpreterError(
                f"the course Python '{shown}' is {interpreter.version_text}, "
                f"but course.yaml requires {requires}"
            )
    return interpreter
