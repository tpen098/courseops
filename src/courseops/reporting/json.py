"""The versioned JSON result envelope shared by every command."""

from __future__ import annotations

import json
from typing import Any

from ..models.diagnostics import Diagnostic
from ..models.result import RESULT_SCHEMA_VERSION, Result


def _diagnostic(item: Diagnostic) -> dict[str, Any]:
    return {
        "rule": item.rule,
        "severity": item.severity.value,
        "message": item.message,
        "suggestion": item.suggestion,
        "path": item.path,
        "line": item.line,
        "column": item.column,
        "module": item.module,
        "item": item.item,
        "suppressed": item.suppressed is not None,
        "suppression_reason": item.suppressed,
    }


def to_dict(result: Result) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "schema_version": RESULT_SCHEMA_VERSION,
        "command": result.command,
        "status": result.status,
        "exit_code": int(result.exit_code),
        "error": result.tooling or result.invalid,
        "course": result.course,
        "scope": {"modules": result.modules},
        "counts": result.counts(),
        "duration_ms": result.duration_ms,
        "diagnostics": [_diagnostic(item) for item in result.diagnostics],
        "suppressions": [
            {"rule": s.rule, "path": s.path, "reason": s.reason, "matched": count}
            for s, count in result.suppressions.items()
        ],
        "artifacts": [],
    }
    if result.data is not None:
        payload["data"] = result.data
    return payload


def to_json(result: Result) -> str:
    return json.dumps(to_dict(result), indent=2, ensure_ascii=False)
