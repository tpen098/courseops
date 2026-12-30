"""Orchestrate ``course export``: preflight, slide PDFs, then the student archive."""

from __future__ import annotations

import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..building.runner import DIST, NO_PRESENTATIONS, PRESENTATIONS, produce
from ..checks.registry import diagnostic
from ..checks.runner import CheckOptions, open_course, run_check
from ..discovery.inventory import Course
from ..models.diagnostics import Severity
from ..models.result import ExitCode, Result
from ..storage.solutions import SOLUTION_ZIP, StorageError
from .packaging import (
    archive_name,
    entry_bytes,
    export_manifest,
    file_records,
    index_entry,
    solution_archive,
    write_atomic,
    zip_bytes,
)
from .selection import PDF_FOLDER, Entry, select_files
from .sync import SyncError, apply_sync, check_target, plan_sync

ARCHIVES = "archives"
REPORTS = "reports"
EXPORT_MANIFEST = "export-manifest.json"
SOLUTIONS_NOTICE = "solutions will be shipped: distribution.solutions is 'zip'"
_WARN_LEFT_OUT = {
    "never shipped",
    "manifest",
    "environment file",
    "symbolic link",
    "outside the course",
}


@dataclass(frozen=True)
class ExportOptions:
    root: Path | None = None
    kind: str = "all"  # "all", "student" or "slides"
    dry_run: bool = False
    target: Path | None = None  # a checked-out student repository to sync into


@dataclass
class StudentExport:
    entries: list[Entry]
    left_out: list[tuple[str, str]]
    notices: list[str] = field(default_factory=list)


def _wants_pdfs(course: Course, kind: str) -> bool:
    if course.manifest.presentations is None or not course.manifest.presentations.decks:
        return False
    return kind in ("all", "slides") or course.manifest.distribution.include_pdfs


def planned_pdfs(course: Course) -> list[tuple[str, Path]]:
    """The PDF each deck exports to, in manifest order."""
    presentations = course.manifest.presentations
    target = course.root / DIST / PRESENTATIONS
    return [(d.id, target / f"{d.id}.pdf") for d in presentations.decks] if presentations else []


def student_export(
    course: Course, result: Result, pdfs: list[tuple[str, Path]]
) -> StudentExport | None:
    """Select every student file and build the generated ones.

    ``pdfs`` lists the exported PDFs to include. Problems become diagnostics on
    ``result``; returns None when the export cannot be made.
    """
    selection = select_files(course)
    for path, why in selection.refused:
        result.diagnostics.append(diagnostic("DS001", f"{path}: {why}", path=path))
    for path, why in selection.left_out:
        if why in _WARN_LEFT_OUT:
            result.diagnostics.append(
                diagnostic("DS002", f"left out of the student export ({why})", path=path)
            )
    if selection.refused:
        return None
    entries = selection.entries
    notices = []
    generated = [index_entry(course)]
    if course.manifest.distribution.solutions == "zip":
        notices.append(SOLUTIONS_NOTICE)
        for module in course.modules:
            try:
                data = solution_archive(course, module)
            except StorageError as error:
                problem = f"cannot build the solution archive: {error}"
                result.diagnostics.append(
                    diagnostic("DS001", problem, path=module.path, module=module.id)
                )
                return None
            if data is not None:
                generated.append(
                    Entry(f"{module.path}/{SOLUTION_ZIP}", "solution archive", data=data)
                )
    if course.manifest.distribution.include_pdfs:
        generated += [Entry(f"{PDF_FOLDER}/{deck}.pdf", "slide PDF", source=p) for deck, p in pdfs]
    taken = {entry.path for entry in generated}
    for entry in entries:
        if entry.path in taken:
            result.diagnostics.append(
                diagnostic(
                    "DS002",
                    "a generated file of the same name replaces this file in the student export",
                    path=entry.path,
                )
            )
    entries = [e for e in entries if e.path not in taken] + generated
    return StudentExport(sorted(entries, key=lambda e: e.path), selection.left_out, notices)


def _preflight(course: Course, result: Result) -> bool:
    check = run_check(CheckOptions(root=course.root))
    errors = [d for d in check.active() if d.severity is Severity.ERROR]
    result.diagnostics.extend(errors)
    return not errors


def _write_archive(course: Course, export: StudentExport) -> dict[str, Any]:
    contents = {entry.path: entry_bytes(entry) for entry in export.entries}
    reasons = {entry.path: entry.reason for entry in export.entries}
    top = course.manifest.course.id
    data = zip_bytes((f"{top}/{path}", body) for path, body in contents.items())
    name = archive_name(course)
    archive = course.root / DIST / ARCHIVES / name
    write_atomic(archive, data)
    with zipfile.ZipFile(archive) as written:
        if written.testzip() is not None or len(written.namelist()) != len(contents):
            raise OSError(f"{name} did not read back as written")
    files = file_records(contents, reasons)
    shown = f"{DIST}/{ARCHIVES}/{name}"
    report = course.root / DIST / REPORTS / EXPORT_MANIFEST
    write_atomic(report, export_manifest(course, shown, files))
    return {"archive": shown, "manifest": f"{DIST}/{REPORTS}/{EXPORT_MANIFEST}", "files": files}


def run_export(options: ExportOptions) -> Result:
    started = time.perf_counter()
    result = Result("export")
    course = open_course(result, CheckOptions(root=options.root))
    if course is not None:
        _export(course, options, result)
    result.sort()
    result.duration_ms = round((time.perf_counter() - started) * 1000)
    return result


def _export(course: Course, options: ExportOptions, result: Result) -> None:
    data: dict[str, Any] = {"kind": options.kind, "dry_run": options.dry_run, "decks": []}
    result.data = data
    student = options.kind in ("all", "student")
    target = None
    if options.target is not None:
        if not student:
            result.invalid = "--to syncs student files; it cannot be used with --kind slides"
            return
        try:
            target = check_target(options.target, course.root)
        except SyncError as error:
            result.invalid = str(error)
            return
    if student and not _preflight(course, result):
        return
    pdfs: list[tuple[str, Path]] = []
    if not _wants_pdfs(course, options.kind):
        if options.kind == "slides" or course.manifest.presentations is None:
            data["skipped"] = NO_PRESENTATIONS
    elif options.dry_run:
        pdfs = planned_pdfs(course)
        data["decks"] = [{"id": deck, "kind": "pdf", "status": "planned"} for deck, _ in pdfs]
    else:
        data["decks"] = produce(course, result, (), "pdf")
        if result.exit_code is not ExitCode.OK:
            return  # no student export with missing or failed PDFs
        pdfs = [(d["id"], course.root / d["output"]) for d in data["decks"]]
    if not student:
        return
    export = student_export(course, result, pdfs)
    if export is None:
        return
    data["notices"] = export.notices
    if target is not None:
        _sync(course, export, target, options.dry_run, result)
        return
    if options.dry_run:
        data["files"] = [{"path": e.path, "reason": e.reason} for e in export.entries]
        data["left_out"] = [{"path": p, "why": w} for p, w in export.left_out]
        return
    data.update(_write_archive(course, export))


def _sync(
    course: Course, export: StudentExport, target: Path, dry_run: bool, result: Result
) -> None:
    contents = {entry.path: entry_bytes(entry) for entry in export.entries if not dry_run}
    if dry_run:  # PDFs are not exported on a dry run, so compare what exists
        contents = {
            e.path: entry_bytes(e) if e.source is None or e.source.is_file() else b""
            for e in export.entries
        }
    try:
        plan = plan_sync(target, contents)
    except SyncError as error:
        result.invalid = str(error)
        return
    for path, why in plan.refused:
        result.diagnostics.append(diagnostic("DS001", f"cannot sync {path}: {why}", path=path))
    assert result.data is not None
    result.data["sync"] = {
        "target": str(target),
        "write": plan.write,
        "remove": plan.remove,
        "unchanged": len(plan.unchanged),
    }
    if plan.refused or dry_run:
        return
    apply_sync(target, course.manifest.course.id, contents, plan)
