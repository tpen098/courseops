"""Readable terminal reports. Plain text when the terminal has no color."""

from __future__ import annotations

from rich.console import Console
from rich.markup import escape

from ..models.diagnostics import Diagnostic, Severity
from ..models.result import Result

_STYLE = {Severity.ERROR: "bold red", Severity.WARNING: "yellow", Severity.INFO: "cyan"}


def _location(item: Diagnostic) -> str:
    if item.path is None:
        return ""
    return f"{item.path}:{item.line}" if item.line else item.path


def render_diagnostic(item: Diagnostic, console: Console) -> None:
    style = "dim" if item.suppressed else _STYLE[item.severity]
    label = "suppressed" if item.suppressed else item.severity.value
    where = _location(item)
    head = f"[{style}]{label:<10}[/] [bold]{item.rule}[/] "
    head += f"{escape(where)}  " if where else ""
    console.print(head + escape(item.message), highlight=False, soft_wrap=True)
    if item.suppressed:
        console.print(f"           reason: {escape(item.suppressed)}", highlight=False)
    elif item.suggestion:
        console.print(f"           {escape(item.suggestion)}", style="dim", highlight=False)


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" + ("" if count == 1 else "s")


def render_result(result: Result, console: Console) -> None:
    """Print every diagnostic, then a one-line summary."""
    for item in result.diagnostics:
        render_diagnostic(item, console)
    message = result.tooling or result.invalid
    if message:
        console.print(f"[bold red]error[/] {escape(message)}", highlight=False)
    counts = result.counts()
    parts = [_plural(counts["error"], "error"), _plural(counts["warning"], "warning")]
    if counts["suppressed"]:
        parts.append(f"{counts['suppressed']} suppressed")
    name = result.course or "course"
    verdict = {"passed": "[green]passed[/]", "failed": "[red]failed[/]"}.get(
        result.status, "[red]could not run[/]"
    )
    console.print(f"{result.command} {escape(name)}: {verdict} ({', '.join(parts)})")


_CASE_STYLE = {"passed": "green", "built": "green", "failed": "bold red", "skipped": "dim"}


def render_test(result: Result, console: Console) -> None:
    """Print one line per case, then the diagnostics and the summary."""
    data = result.data or {}
    if data.get("python"):
        python = data["python"]
        console.print(
            f"Python {python['version']} ({escape(' '.join(python['command']))})",
            highlight=False,
        )
    for case in data.get("cases", []):
        name = f"{case['module']}/{case['id']}"
        if case["candidate"]:
            name += f" [{case['candidate']}]"
        status = case["status"]
        note = f"  ({escape(case['skip_reason'])})" if case["skip_reason"] else ""
        console.print(
            f"[{_CASE_STYLE[status]}]{status:<8}[/] {case['kind']:<8} {escape(name)}{note}",
            highlight=False,
            soft_wrap=True,
        )
    render_result(result, console)


def render_build(result: Result, console: Console) -> None:
    """Print one line per deck, then the diagnostics and the summary."""
    data = result.data or {}
    if data.get("skipped"):
        console.print(f"[dim]skipped[/]  {escape(data['skipped'])}", highlight=False)
    for deck in data.get("decks", []):
        status = deck["status"]
        where = f"  {escape(deck['output'])}" if deck["output"] else ""
        console.print(
            f"[{_CASE_STYLE[status]}]{status:<8}[/] {deck['kind']:<4} {escape(deck['id'])}{where}",
            highlight=False,
            soft_wrap=True,
        )
    render_result(result, console)


def render_export(result: Result, console: Console) -> None:
    """Print the decks, the student files (on a dry run) and what was written."""
    data = result.data or {}
    for notice in data.get("notices", []):
        console.print(f"[bold yellow]notice[/]   {escape(notice)}", highlight=False)
    sync = data.get("sync")
    if sync:
        verb = "Would sync" if data.get("dry_run") else "Synced"
        console.print(
            f"{verb} {escape(sync['target'])}: {len(sync['write'])} to write, "
            f"{len(sync['remove'])} to remove, {sync['unchanged']} unchanged",
            highlight=False,
        )
        for path in sync["write"]:
            console.print(f"  [green]write[/]  {escape(path)}", highlight=False)
        for path in sync["remove"]:
            console.print(f"  [red]remove[/] {escape(path)}", highlight=False)
        render_result(result, console)
        return
    if data.get("dry_run") and "files" in data:
        console.print(f"Student export would contain {len(data['files'])} files:")
        for item in data["files"]:
            console.print(
                f"  {escape(item['path'])}  [dim]({escape(item['reason'])})[/]", highlight=False
            )
        for deck in data.get("decks", []):
            console.print(f"  [dim]PDF of deck '{escape(deck['id'])}' is exported first[/]")
        console.print(
            "[dim]Review this list: anything in notes/, exercises/ and assets/ ships.[/]",
            highlight=False,
        )
    elif data.get("archive"):
        console.print(
            f"Wrote {escape(data['archive'])} ({len(data['files'])} files) and "
            f"{escape(data['manifest'])}",
            highlight=False,
        )
    if not data.get("dry_run") or "files" not in data:
        render_build(result, console)
        return
    render_result(result, console)


def render_publish(result: Result, console: Console) -> None:
    """Print the plan on a dry run, or what was created and the remaining step."""
    data = result.data or {}
    if data.get("dry_run"):
        console.print("Would run these steps:")
        for number, step in enumerate(data.get("steps", []), start=1):
            console.print(f"  {number}. {escape(step)}", highlight=False)
    for repository in data.get("created", []):
        console.print(f"[green]created[/]  {escape(repository)}", highlight=False)
    if data.get("created") and len(data["created"]) == 2:
        console.print(
            "Last step, yours: create a fine-grained token with contents and pull request "
            "access to the student repository, then run:",
            highlight=False,
        )
        console.print(f"  {escape(data['secret'])}", highlight=False)
    render_result(result, console)


_MIGRATE_SECTIONS = (
    ("renames", "Rename", lambda i: f"{i['from']}  ->  {i['to']}  ({i['why']})"),
    ("manifests", "Write", lambda i: f"{i['path']}  ({i['needs']})"),
    ("repacks", "Re-pack", lambda i: f"{i['path']}: {i['what']}"),
    ("translations", "Declare", lambda i: f"{i['path']}  ->  {i['to']}  ({i['why']})"),
    ("deletions", "Delete later", lambda i: f"{i['path']}  ({i['why']})"),
    ("manual", "Decide by hand", lambda i: f"{i['path']}: {i['what']}"),
)


def render_migrate(result: Result, console: Console) -> None:
    """Print the migration report, grouped by kind of change."""
    data = result.data or {}
    if data:
        console.print(f"Found {data['modules']} module folders. Nothing was changed.")
    for key, title, line in _MIGRATE_SECTIONS:
        items = data.get(key, [])
        if not items:
            continue
        console.print(f"[bold]{title}[/] ({len(items)})")
        for item in items:
            console.print(f"  {escape(line(item))}", highlight=False, soft_wrap=True)
    message = result.invalid or result.tooling
    if message:
        console.print(f"[bold red]error[/] {escape(message)}", highlight=False)


def format_minutes(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest}m"
    return f"{hours}h" if not rest else f"{hours}h {rest:02d}m"


def render_info(result: Result, console: Console) -> None:
    """Print the course summary, then any problems that kept parts of it unknown."""
    from rich.table import Table

    data = result.data
    if data is None:
        render_result(result, console)
        return
    course = data["course"]
    heading = f"[bold]{escape(course['name'])}[/] ({course['id']}"
    heading += f", release {escape(course['release'])})" if course["release"] else ")"
    console.print(heading, highlight=False)
    if course["description"]:
        console.print(escape(course["description"]), highlight=False)

    table = Table(box=None, pad_edge=False, header_style="bold")
    for column in ("#", "Module", "Folder", "Title", "Minutes", "Needs", "Examples", "Exercises"):
        justify = "right" if column in ("#", "Minutes", "Examples", "Exercises") else "left"
        table.add_column(column, justify=justify)
    for number, module in enumerate(data["modules"], start=1):
        table.add_row(
            str(number),
            module["id"],
            escape(module["folder"].rsplit("/", 1)[-1] if module["folder"] else "missing"),
            escape(module["title"] or "?"),
            str(module["duration"] or "?"),
            ", ".join(module["prerequisites"]) or "-",
            str(module["examples"]),
            f"{module['exercises']} ({module['solutions']} solutions)"
            if module["exercises"]
            else "0",
        )
    console.print(table)
    total = data["total_minutes"]
    console.print(f"Total: {total} minutes ({format_minutes(total)})", highlight=False)

    presentations = data["presentations"]
    if presentations is None:
        console.print("Presentations: none")
    else:
        decks = ", ".join(
            f"{d['id']} ({', '.join(d['modules']) or 'no modules'})" for d in presentations["decks"]
        )
        console.print(
            f"Presentations: {presentations['engine']} in {presentations['directory']}: "
            f"{decks or 'no decks'}",
            highlight=False,
        )
    for item in result.diagnostics:
        render_diagnostic(item, console)
