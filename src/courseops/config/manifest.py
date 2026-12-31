"""Strict, versioned models for ``course.yaml`` and ``module.yaml`` (schema version 1)."""

from __future__ import annotations

import ast
import re
from collections import Counter
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

from .types import RelPath, Slug, Text

SCHEMA_VERSION = 1

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
_STUDENT_REPO = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$")
_SYNTAX_EXCEPTIONS = {"SyntaxError", "IndentationError", "TabError"}
_AST_NODES = {
    name
    for name, value in vars(ast).items()
    if isinstance(value, type) and issubclass(value, ast.AST)
}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


def _duplicates(values: list[str]) -> list[str]:
    return sorted(value for value, count in Counter(values).items() if count > 1)


def _require_unique(values: list[str], what: str) -> None:
    repeated = _duplicates(values)
    if repeated:
        raise ValueError(f"{what} must be unique; repeated: {', '.join(repeated)}")


# --- course.yaml ---------------------------------------------------------------


class CourseInfo(_Model):
    id: Slug
    name: Text
    description: str | None = None
    language: Literal["python"]
    release: str | None = None


class PythonConfig(_Model):
    requires: str | None = None
    command: list[Text] = Field(default=["python"], min_length=1)


class Deck(_Model):
    id: Slug
    file: RelPath
    modules: list[Slug] = []
    with_clicks: bool | None = None  # None: use the presentations setting


class Presentations(_Model):
    engine: Literal["slidev"]
    directory: RelPath = "slides"
    with_clicks: bool = False  # PDFs get a page for every click step
    decks: list[Deck] = []

    def clicks(self, deck: Deck) -> bool:
        return self.with_clicks if deck.with_clicks is None else deck.with_clicks

    @model_validator(mode="after")
    def _unique_decks(self) -> Self:
        _require_unique([deck.id for deck in self.decks], "deck IDs")
        return self


class Ignore(_Model):
    """A scoped suppression. Its rule, path and reason are checked as CF002."""

    rule: str
    path: str
    reason: str


class Checks(_Model):
    warnings_as_errors: bool = False
    ignore: list[Ignore] = []


class Distribution(_Model):
    include_root: list[RelPath] = []
    include_public_tests: bool = False
    include_pdfs: bool = True
    solutions: Literal["none", "zip"] = "none"
    student_repo: str | None = None

    @model_validator(mode="after")
    def _repo_name(self) -> Self:
        if self.student_repo is not None and not _STUDENT_REPO.match(self.student_repo):
            raise ValueError("student_repo must look like 'owner/name'")
        return self


class CourseManifest(_Model):
    version: Literal[1]
    course: CourseInfo
    modules: list[Slug] = Field(min_length=1)
    python: PythonConfig = PythonConfig()
    presentations: Presentations | None = None
    checks: Checks = Checks()
    distribution: Distribution = Distribution()

    @model_validator(mode="after")
    def _unique_modules(self) -> Self:
        _require_unique(self.modules, "module IDs")
        return self


# --- module.yaml ---------------------------------------------------------------

_OUTPUT_FIELDS = ("stdin", "args", "stdout", "stderr", "exit_code", "raises")


class Example(_Model):
    id: Slug
    file: RelPath | None = None
    pytest: RelPath | None = None
    stdin: str | None = None
    args: list[str] = []
    stdout: str | None = None
    stderr: str | None = None
    exit_code: int | None = None
    raises: str | None = None
    execute: bool = True
    timeout: float | None = Field(default=None, gt=0)
    fixtures: list[RelPath] = []
    syntax_error: bool = False
    expect_failures: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        given = self.model_fields_set
        if (self.file is None) == (self.pytest is None):
            raise ValueError("an example declares exactly one of 'file' or 'pytest'")
        if self.raises is not None:
            if self.raises in _SYNTAX_EXCEPTIONS:
                raise ValueError(
                    f"'raises: {self.raises}' is not allowed; mark a file that does not "
                    "parse on purpose with 'syntax_error: true'"
                )
            if not _IDENTIFIER.match(self.raises):
                raise ValueError(f"'raises' must be an exception class name, not {self.raises!r}")
        if self.pytest is not None:
            extra = sorted(given - {"id", "pytest", "expect_failures", "timeout", "fixtures"})
            if extra:
                raise ValueError(f"a 'pytest' example does not take: {', '.join(extra)}")
        elif "expect_failures" in given:
            raise ValueError("'expect_failures' applies only to 'pytest' examples")
        if self.syntax_error:
            extra = sorted(given - {"id", "file", "syntax_error"})
            if extra:
                raise ValueError(
                    "an example with 'syntax_error: true' is never run, so it does not "
                    f"take: {', '.join(extra)}"
                )
        if not self.execute:
            extra = sorted(given & {*_OUTPUT_FIELDS, "timeout", "fixtures"})
            if extra:
                raise ValueError(
                    f"an example with 'execute: false' is not run, so it does not take: "
                    f"{', '.join(extra)}"
                )
        return self


_AST_PREDICATES = (
    "require",
    "forbid",
    "require_def",
    "require_import",
    "require_call",
    "forbid_call",
)


class AstRule(_Model):
    require: str | None = None
    forbid: str | None = None
    require_def: str | None = None
    require_import: str | None = None
    require_call: str | None = None
    forbid_call: str | None = None
    scope: str | None = None
    message: Text

    @model_validator(mode="after")
    def _one_predicate(self) -> Self:
        chosen = [name for name in _AST_PREDICATES if getattr(self, name) is not None]
        if len(chosen) != 1:
            raise ValueError(f"an AST rule takes exactly one of: {', '.join(_AST_PREDICATES)}")
        name = chosen[0]
        value = getattr(self, name)
        if name in ("require", "forbid") and value not in _AST_NODES:
            raise ValueError(f"'{value}' is not a Python AST node type, such as 'For'")
        if name != "require" and name != "forbid" and not _IDENTIFIER.match(value):
            raise ValueError(f"'{name}' must be a name or dotted name, not {value!r}")
        if self.scope is not None and not _IDENTIFIER.match(self.scope):
            raise ValueError(f"'scope' must be a function or class name, not {self.scope!r}")
        return self


class Exercise(_Model):
    id: Slug
    mode: Literal["implement", "write-tests"] = "implement"
    starter: RelPath
    target: RelPath | None = None
    solutions: list[RelPath] = []
    tests: list[RelPath] = []
    public_tests: bool = False
    syntax_error: bool = False
    ast: list[AstRule] = []

    @model_validator(mode="after")
    def _complete(self) -> Self:
        if not self.solutions:
            raise ValueError("an exercise needs at least one solution")
        _require_unique(self.solutions, "solutions")
        if self.mode == "implement":
            if not self.tests:
                raise ValueError("an exercise needs at least one test")
            if self.target is not None:
                raise ValueError("'target' applies only to 'mode: write-tests' exercises")
        else:
            if self.target is None:
                raise ValueError("a 'write-tests' exercise needs a 'target'")
            if self.tests:
                raise ValueError(
                    "a 'write-tests' exercise takes no 'tests'; its solutions are tests"
                )
            if self.public_tests:
                raise ValueError("'public_tests' does not apply to 'write-tests' exercises")
        return self


class ModuleManifest(_Model):
    title: Text
    duration: PositiveInt
    prerequisites: list[Slug] = []
    objectives: list[Text] = []
    examples: list[Example] = []
    exercises: list[Exercise] = []

    @model_validator(mode="after")
    def _unique(self) -> Self:
        _require_unique(self.prerequisites, "prerequisites")
        _require_unique([example.id for example in self.examples], "example IDs")
        _require_unique([exercise.id for exercise in self.exercises], "exercise IDs")
        return self
