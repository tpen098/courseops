"""Run ``course migrate``: a report only, never a change."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from ..models.result import Result
from .report import migration_report


@dataclass(frozen=True)
class MigrateOptions:
    root: Path | None = None
    dry_run: bool = False


def run_migrate(options: MigrateOptions) -> Result:
    started = time.perf_counter()
    result = Result("migrate")
    root = (options.root or Path.cwd()).resolve()
    if not options.dry_run:
        result.invalid = (
            "migrate only reports: run it with --dry-run. Applying a migration is a "
            "separate, reviewed change"
        )
    elif not root.is_dir():
        result.invalid = f"{root} is not a folder"
    else:
        result.data = migration_report(root)
        result.course = root.name
    result.duration_ms = round((time.perf_counter() - started) * 1000)
    return result
