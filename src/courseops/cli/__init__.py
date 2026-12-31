"""Typer command declarations and option handling. Keep it thin: no domain logic here."""

from __future__ import annotations

import sys
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape

from .. import __version__
from ..building.runner import BuildOptions, run_build
from ..checks.registry import RULES, get_rule, rules_markdown
from ..checks.runner import CheckOptions, locate, run_check, run_info
from ..discovery.inventory import RootNotFoundError
from ..distribution.runner import ExportOptions, run_export
from ..migration.runner import MigrateOptions, run_migrate
from ..models.result import ExitCode, Result
from ..publishing.runner import PublishOptions, run_publish
from ..reporting.human import (
    render_build,
    render_export,
    render_info,
    render_migrate,
    render_publish,
    render_result,
    render_test,
)
from ..reporting.json import to_json
from ..scaffolding.create import ScaffoldError, add_module, init_course
from ..testing.runner import TestOptions, run_test

app = typer.Typer(
    help="Validate, test, build and distribute Git-based programming course repositories.",
    no_args_is_help=True,
    add_completion=False,
)


class Format(StrEnum):
    human = "human"
    json = "json"


RootOption = Annotated[
    Path | None,
    typer.Option(
        "--root",
        help="Course root folder. Defaults to the nearest folder above with a course.yaml.",
        file_okay=False,
        show_default=False,
    ),
]
FormatOption = Annotated[
    Format, typer.Option("--format", help="Output format. JSON goes to stdout, one document.")
]


def _show_version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def root(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_show_version,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """Validate, test, build and distribute Git-based programming course repositories."""


def _finish(result: Result, output: Format) -> None:
    if output is Format.json:
        sys.stdout.write(to_json(result) + "\n")
    elif result.command == "info":
        render_info(result, Console())
    elif result.command == "test":
        render_test(result, Console())
    elif result.command == "build":
        render_build(result, Console())
    elif result.command == "export":
        render_export(result, Console())
    elif result.command == "publish":
        render_publish(result, Console())
    elif result.command == "migrate":
        render_migrate(result, Console())
    else:
        render_result(result, Console())
    raise typer.Exit(int(result.exit_code))


def _refuse(message: str) -> None:
    console = Console(stderr=True, soft_wrap=True)
    console.print("[bold red]error[/] " + escape(message), highlight=False)
    raise typer.Exit(int(ExitCode.INVALID))


@app.command()
def init(
    destination: Annotated[
        Path, typer.Argument(help="Folder to create. Must not exist or be empty.")
    ],
    course_id: Annotated[
        str | None, typer.Option("--id", help="Course ID. Defaults to the folder name.")
    ] = None,
    name: Annotated[
        str | None, typer.Option("--name", help="Course name. Defaults to the ID in words.")
    ] = None,
    workflows: Annotated[
        bool,
        typer.Option(
            "--workflows/--no-workflows",
            help="Write GitHub Actions workflows for checks and student delivery.",
        ),
    ] = True,
    publish_after: Annotated[
        bool,
        typer.Option(
            "--publish", help="Then run 'course publish' in the new folder. Creates repositories."
        ),
    ] = False,
    owner: Annotated[
        str | None, typer.Option("--owner", help="With --publish: the GitHub owner.")
    ] = None,
) -> None:
    """Create a minimal course that passes 'course check'."""
    try:
        written = init_course(destination, course_id, name, workflows)
    except ScaffoldError as error:
        _refuse(str(error))
    if publish_after:
        Console().print(f"Created {destination}; publishing it.", highlight=False)
        _finish(run_publish(PublishOptions(root=destination, owner=owner)), Format.human)
    console = Console()
    console.print(f"Created {destination} with {len(written)} files:", highlight=False)
    for path in written:
        console.print(f"  {path.relative_to(destination).as_posix()}", highlight=False)
    console.print(f"Next: cd {destination} && course check", highlight=False)


@app.command()
def add(
    module_id: Annotated[str, typer.Argument(help="New module ID, such as 'loops'.")],
    after: Annotated[
        str | None, typer.Option("--after", help="Insert after this module ID.")
    ] = None,
    title: Annotated[
        str | None, typer.Option("--title", help="Module title. Defaults to the ID in words.")
    ] = None,
    duration: Annotated[int, typer.Option("--duration", help="Planned minutes.")] = 60,
    root: RootOption = None,
) -> None:
    """Add a module folder with a module.yaml and list it in course.yaml."""
    try:
        course_root = locate(CheckOptions(root=root))
        added = add_module(course_root, module_id, after, title, duration)
    except (RootNotFoundError, ScaffoldError) as error:
        _refuse(str(error))
    console = Console()
    shown = added.manifest.relative_to(course_root).as_posix()
    console.print(f"Created {shown} and listed '{module_id}' in course.yaml.", highlight=False)
    console.print("Next: add objectives and content, then run course check.", highlight=False)


@app.command()
def info(root: RootOption = None, output: FormatOption = Format.human) -> None:
    """Show the course: modules in order, minutes, prerequisites, exercises and decks."""
    _finish(run_info(CheckOptions(root=root)), output)


@app.command()
def check(
    root: RootOption = None,
    module: Annotated[
        list[str] | None,
        typer.Option("--module", "-m", help="Check only this module ID. Repeatable."),
    ] = None,
    changed: Annotated[
        str | None,
        typer.Option(
            "--changed",
            metavar="[REF]",
            help="Check only modules with files changed since a Git ref. Without a ref, "
            "since the merge base with the default branch. course.yaml and cross-module "
            "rules are always checked.",
            show_default=False,
        ),
    ] = None,
    warnings_as_errors: Annotated[
        bool, typer.Option("--warnings-as-errors", help="Fail on warnings too.")
    ] = False,
    output: FormatOption = Format.human,
) -> None:
    """Run static checks. Never runs course code."""
    options = CheckOptions(
        root=root,
        modules=tuple(module or ()),
        changed=changed is not None,
        since=changed or None,
        warnings_as_errors=warnings_as_errors,
    )
    _finish(run_check(options), output)


@app.command()
def test(
    root: RootOption = None,
    module: Annotated[
        list[str] | None,
        typer.Option("--module", "-m", help="Test only this module ID. Repeatable."),
    ] = None,
    example: Annotated[
        list[str] | None,
        typer.Option("--example", help="Run only this example, as module/id. Repeatable."),
    ] = None,
    exercise: Annotated[
        list[str] | None,
        typer.Option("--exercise", help="Assess only this exercise, as module/id. Repeatable."),
    ] = None,
    jobs: Annotated[
        int, typer.Option("--jobs", "-j", min=1, help="Run this many cases at once.")
    ] = 1,
    keep_workspace: Annotated[
        bool,
        typer.Option("--keep-workspace", help="Keep the temporary folder of each failed case."),
    ] = False,
    output: FormatOption = Format.human,
) -> None:
    """Run examples and assess every solution with the course's Python."""
    options = TestOptions(
        root=root,
        modules=tuple(module or ()),
        examples=tuple(example or ()),
        exercises=tuple(exercise or ()),
        jobs=jobs,
        keep_workspace=keep_workspace,
    )
    _finish(run_test(options), output)


@app.command()
def build(
    root: RootOption = None,
    deck: Annotated[
        list[str] | None,
        typer.Option("--deck", "-d", help="Build only this deck ID. Repeatable."),
    ] = None,
    visual: Annotated[
        bool,
        typer.Option(
            "--visual",
            help="Then render every slide in a browser and report overflow, missing images "
            "and errors. Needs Playwright in the slides folder.",
        ),
    ] = False,
    output: FormatOption = Format.human,
) -> None:
    """Build the Slidev decks into dist/presentations with the course's own Slidev."""
    options = BuildOptions(root=root, decks=tuple(deck or ()), visual=visual)
    _finish(run_build(options), output)


class Kind(StrEnum):
    all = "all"
    student = "student"
    slides = "slides"


@app.command()
def export(
    root: RootOption = None,
    kind: Annotated[
        Kind,
        typer.Option(
            "--kind",
            help="slides: deck PDFs. student: the student archive, with PDFs when "
            "distribution.include_pdfs is on. all: both.",
        ),
    ] = Kind.all,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run", help="List what the student export would contain; write nothing."
        ),
    ] = False,
    to: Annotated[
        Path | None,
        typer.Option(
            "--to",
            help="Sync the student files and PDFs into this checked-out student repository "
            "instead of writing an archive. Never commits or pushes.",
            file_okay=False,
            show_default=False,
        ),
    ] = None,
    output: FormatOption = Format.human,
) -> None:
    """Export slide PDFs and a student archive into dist/, or sync a student repository."""
    options = ExportOptions(root=root, kind=kind.value, dry_run=dry_run, target=to)
    _finish(run_export(options), output)


@app.command()
def publish(
    root: RootOption = None,
    owner: Annotated[
        str | None,
        typer.Option("--owner", help="GitHub user or organization. Defaults to your gh account."),
    ] = None,
    author_repo: Annotated[
        str | None,
        typer.Option("--author-repo", help="Authoring repository name. Default: <id>-source."),
    ] = None,
    student_repo: Annotated[
        str | None,
        typer.Option("--student-repo", help="Student repository name. Default: <id>."),
    ] = None,
    student_private: Annotated[
        bool, typer.Option("--student-private", help="Make the student repository private.")
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Print the steps; change nothing.")
    ] = False,
    output: FormatOption = Format.human,
) -> None:
    """Create the private authoring and public student repositories with your gh CLI."""
    options = PublishOptions(
        root=root,
        owner=owner,
        author_repo=author_repo,
        student_repo=student_repo,
        student_private=student_private,
        dry_run=dry_run,
    )
    _finish(run_publish(options), output)


@app.command()
def migrate(
    root: Annotated[
        Path | None,
        typer.Option(
            "--root",
            help="The existing course folder. Defaults to the current folder.",
            file_okay=False,
            show_default=False,
        ),
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Required: report what to change; write nothing.")
    ] = False,
    output: FormatOption = Format.human,
) -> None:
    """Report what an existing course needs to meet the repository contract."""
    _finish(run_migrate(MigrateOptions(root=root, dry_run=dry_run)), output)


@app.command()
def explain(
    rule: Annotated[
        str | None, typer.Argument(help="Rule ID, such as PY001.", show_default=False)
    ] = None,
    all_rules: Annotated[
        bool, typer.Option("--all", help="Print every rule as Markdown, as in the rule reference.")
    ] = False,
) -> None:
    """Explain a rule: what it means, how to fix it, and an example."""
    if all_rules:
        sys.stdout.write(rules_markdown())
        return
    if rule is None:
        _refuse("name a rule, such as PY001, or use --all")
    found = get_rule(rule)
    console = Console()
    if found is None:
        console.print(f"Unknown rule '{rule}'. Known rules: {', '.join(RULES)}", highlight=False)
        raise typer.Exit(int(ExitCode.INVALID))
    suppressible = "yes" if found.suppressible else "no"
    console.print(f"[bold]{found.id}[/] {found.title}", highlight=False)
    console.print(f"Severity: {found.severity.value}. Can be suppressed: {suppressible}.")
    console.print()
    console.print(found.explanation, highlight=False, markup=False)
    console.print()
    console.print("[bold]Fix[/]", highlight=False)
    console.print(found.remediation, highlight=False, markup=False)
    console.print()
    console.print("[bold]Example[/]", highlight=False)
    console.print(found.example, highlight=False, markup=False)


def _optional_values(args: list[str]) -> list[str]:
    """Let ``--changed`` take an optional value: a bare ``--changed`` means no ref."""
    result = []
    for index, arg in enumerate(args):
        following = args[index + 1] if index + 1 < len(args) else None
        if arg == "--changed" and (following is None or following.startswith("-")):
            arg = "--changed="
        result.append(arg)
    return result


def main() -> None:
    """Console entry point."""
    app(args=_optional_values(sys.argv[1:]))
