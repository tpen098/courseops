"""The result of one command: diagnostics, scope, counts and the exit code."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any

from .diagnostics import Diagnostic, Severity, Suppression

RESULT_SCHEMA_VERSION = 1


class ExitCode(IntEnum):
    OK = 0
    FAILED = 1
    INVALID = 2
    TOOLING = 3


# Rules whose errors mean the configuration itself is invalid (exit 2).
CONFIG_RULES = frozenset({"CF001"})


@dataclass
class Result:
    command: str
    diagnostics: list[Diagnostic] = field(default_factory=list)
    course: str | None = None
    modules: list[str] = field(default_factory=list)
    module_order: dict[str, int] = field(default_factory=dict)
    suppressions: dict[Suppression, int] = field(default_factory=dict)
    data: dict[str, Any] | None = None
    duration_ms: int = 0
    invalid: str | None = None  # invalid invocation or unavailable selection
    tooling: str | None = None  # missing tool or infrastructure failure

    def active(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.suppressed is None]

    def counts(self) -> dict[str, int]:
        counts = {severity.value: 0 for severity in Severity}
        for item in self.active():
            counts[item.severity.value] += 1
        counts["suppressed"] = len(self.diagnostics) - len(self.active())
        return counts

    @property
    def exit_code(self) -> ExitCode:
        errors = [d for d in self.active() if d.severity is Severity.ERROR]
        if self.tooling:
            return ExitCode.TOOLING
        if self.invalid or any(d.rule in CONFIG_RULES for d in errors):
            return ExitCode.INVALID
        if errors:
            return ExitCode.FAILED
        return ExitCode.OK

    @property
    def status(self) -> str:
        return {ExitCode.OK: "passed", ExitCode.FAILED: "failed"}.get(self.exit_code, "error")

    def sort(self) -> None:
        """Order by module sequence, then path, line, column and rule ID."""

        def key(item: Diagnostic) -> tuple:
            position = self.module_order.get(item.module, -1) if item.module else -1
            return (position, item.path or "", item.line or 0, item.column or 0, item.rule)

        self.diagnostics.sort(key=key)
