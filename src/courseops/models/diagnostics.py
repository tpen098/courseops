"""Diagnostic records produced by checks and shown by every report."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass(frozen=True)
class Diagnostic:
    """One finding: which rule, how bad, where, and what to do about it."""

    rule: str
    severity: Severity
    message: str
    path: str | None = None
    line: int | None = None
    column: int | None = None
    module: str | None = None
    item: str | None = None  # example, exercise or deck ID
    suggestion: str | None = None
    suppressed: str | None = None  # the reason, when a suppression applies

    def suppress(self, reason: str) -> Diagnostic:
        return replace(self, suppressed=reason)

    def escalate(self) -> Diagnostic:
        if self.severity is Severity.WARNING:
            return replace(self, severity=Severity.ERROR)
        return self


@dataclass(frozen=True)
class Suppression:
    """A validated ``checks.ignore`` entry: one rule, one path scope, one reason."""

    rule: str
    path: str
    reason: str

    def matches(self, diagnostic: Diagnostic) -> bool:
        if diagnostic.rule != self.rule or diagnostic.path is None:
            return False
        scope = self.path.rstrip("/")
        return diagnostic.path == scope or diagnostic.path.startswith(scope + "/")
