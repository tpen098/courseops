"""Python syntax checking by compiling source text. Compiling never runs the code."""

from __future__ import annotations

import warnings
from dataclasses import dataclass


@dataclass(frozen=True)
class SyntaxProblem:
    message: str
    line: int | None = None
    column: int | None = None


def find_syntax_problem(source: bytes, filename: str) -> SyntaxProblem | None:
    """Return the first syntax problem in ``source``, or None if it compiles."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            compile(source, filename, "exec", dont_inherit=True)
        except SyntaxError as error:  # includes IndentationError and TabError
            kind = type(error).__name__
            return SyntaxProblem(f"{kind}: {error.msg}", error.lineno, error.offset)
        except ValueError as error:  # e.g. null bytes
            return SyntaxProblem(f"cannot compile: {error}")
    return None
