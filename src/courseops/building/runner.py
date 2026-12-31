"""Build and export the course's Slidev decks into ``dist/presentations``."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from ..adapters.slidev.build import Output, SlidevMissing, build_site, export_pdf
from ..adapters.slidev.visual import visual_check
from ..checks.curriculum import check_curriculum
from ..checks.presentations import check_presentations
from ..checks.registry import diagnostic
from ..checks.runner import CheckOptions, open_course
from ..checks.suppressions import apply_suppressions, validate_ignores
from ..discovery.inventory import Course
from ..discovery.paths import to_posix
from ..models.diagnostics import Diagnostic, Severity
from ..models.result import Result

DIST = "dist"
PRESENTATIONS = "presentations"
NO_PRESENTATIONS = "course.yaml declares no presentations, so there is nothing to build"


@dataclass(frozen=True)
class BuildOptions:
    root: Path | None = None
    decks: tuple[str, ...] = ()  # deck IDs; empty means every deck
    visual: bool = False  # render each built deck in a browser and measure it


def deck_preflight(course: Course) -> list[Diagnostic]:
    """Return the static deck diagnostics: missing files and broken imports."""
    found = [*check_curriculum(course), *check_presentations(course)]
    return [d for d in found if d.rule.startswith("SL") or (d.rule == "ST006" and d.item)]


def unknown_decks(course: Course, wanted: tuple[str, ...]) -> list[str]:
    presentations = course.manifest.presentations
    known = {deck.id for deck in presentations.decks} if presentations else set()
    return [deck for deck in wanted if deck not in known]


def produce(
    course: Course, result: Result, wanted: tuple[str, ...], kind: str, visual: bool = False
) -> list[dict[str, object]]:
    """Build (``kind="site"``) or export (``kind="pdf"``) the selected decks.

    Static problems skip a deck; failures become SL001 diagnostics on
    ``result``. A missing Slidev sets ``result.tooling``. Returns one record
    per deck, in manifest order.
    """
    presentations = course.manifest.presentations
    if presentations is None:
        return []
    directory = course.root / presentations.directory.rstrip("/")
    preflight = deck_preflight(course)
    result.diagnostics.extend(preflight)
    blocked = {d.item for d in preflight if d.severity is Severity.ERROR}
    target_dir = course.root / DIST / PRESENTATIONS
    records: list[dict[str, object]] = []
    for deck in presentations.decks:
        if wanted and deck.id not in wanted:
            continue
        record: dict[str, object] = {"id": deck.id, "kind": kind, "output": None, "bytes": 0}
        records.append(record)
        if deck.id in blocked or result.tooling:
            record["status"] = "skipped"
            continue
        target = target_dir / (f"{deck.id}.pdf" if kind == "pdf" else deck.id)
        try:
            if kind == "pdf":
                output: Output = export_pdf(
                    directory, deck.file, target, with_clicks=presentations.clicks(deck)
                )
            else:
                output = build_site(directory, deck.file, target)
        except SlidevMissing as error:
            result.tooling = str(error)
            record["status"] = "skipped"
            continue
        if output.path is None:
            record["status"] = "failed"
            verb = "export to PDF" if kind == "pdf" else "build"
            result.diagnostics.append(
                diagnostic(
                    "SL001",
                    f"deck '{deck.id}' failed to {verb}: {output.error}",
                    path=to_posix(directory / deck.file, course.root),
                    item=deck.id,
                )
            )
            continue
        record.update(status="built", output=to_posix(output.path, course.root), bytes=output.size)
        if visual and kind == "site" and not result.tooling:
            source = to_posix(directory / deck.file, course.root)
            try:
                _visual(course, result, deck.id, source, directory, output.path, record)
            except SlidevMissing as error:
                result.tooling = str(error)
    return records


def _visual(
    course: Course,
    result: Result,
    deck: str,
    source: str,
    directory: Path,
    site: Path,
    record: dict[str, object],
) -> None:
    shots = course.root / DIST / "reports" / "screenshots" / deck
    report = visual_check(directory, site, shots)
    if report.failure:
        result.diagnostics.append(
            diagnostic("SL001", f"deck '{deck}': {report.failure}", path=source, item=deck)
        )
    problems = 0
    for slide in report.slides:
        where = f"deck '{deck}' slide {slide.number}"
        shot = ""
        if slide.screenshot and Path(slide.screenshot).is_file():
            shot = f" (screenshot: {to_posix(Path(slide.screenshot), course.root)})"
        found = [
            *(("SL002", f"{where}: {item}{shot}") for item in slide.overflow),
            *(
                ("SL003", f"{where}: image '{src}' did not load{shot}")
                for src in slide.missing_images
            ),
            *(("SL001", f"{where}: {error}{shot}") for error in slide.errors),
        ]
        problems += bool(found)
        for rule, message in found:
            result.diagnostics.append(diagnostic(rule, message, path=source, item=deck))
    record["slides"] = len(report.slides)
    record["slides_with_problems"] = problems


def run_build(options: BuildOptions, kind: str = "site") -> Result:
    """Build the selected decks with the course's own Slidev."""
    started = time.perf_counter()
    result = Result("build")
    course = open_course(result, CheckOptions(root=options.root))
    if course is not None:
        unknown = unknown_decks(course, options.decks)
        if unknown:
            result.invalid = f"unknown deck ID: {', '.join(unknown)}"
        elif course.manifest.presentations is None:
            result.data = {"decks": [], "skipped": NO_PRESENTATIONS}
        else:
            decks = produce(course, result, options.decks, kind, options.visual)
            result.data = {"decks": decks}
            ignores = course.manifest.checks.ignore
            suppressions, problems = validate_ignores(ignores, {})
            found = [*problems, *result.diagnostics]
            result.diagnostics, result.suppressions = apply_suppressions(found, suppressions)
    result.sort()
    result.duration_ms = round((time.perf_counter() - started) * 1000)
    return result
