"""Build decks and export PDFs with the course's own, project-local Slidev.

The toolkit never installs Node packages. It runs the ``slidev`` command that
the course's presentation folder already has in ``node_modules/.bin``, writes
into a temporary path next to the target and moves the result into place only
when it is complete and nonempty.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from ...execution.process import LaunchError, child_environment, run_process

DEFAULT_TIMEOUT = 600.0
_PASSED_THROUGH = ("CI", "PLAYWRIGHT_BROWSERS_PATH", "NODE_OPTIONS", "npm_config_cache")
_TAIL_LINES = 15
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_STACK = re.compile(r"^\s+at\s")
_ERROR = re.compile(r"\berror\b", re.IGNORECASE)


class SlidevMissing(Exception):
    """The presentation folder has no installed Slidev command."""


@dataclass(frozen=True)
class Output:
    path: Path | None  # the finished site folder or PDF, None on failure
    size: int = 0  # bytes written
    error: str | None = None  # why the deck failed, for the diagnostic


def slidev_command(directory: Path) -> list[str]:
    """Return the project-local Slidev command, or raise :class:`SlidevMissing`."""
    name = "slidev.cmd" if sys.platform == "win32" else "slidev"
    command = directory / "node_modules" / ".bin" / name
    if not command.is_file():
        raise SlidevMissing(
            f"Slidev is not installed in {directory.name}/: run 'npm install' there first "
            "(the toolkit never installs packages)"
        )
    return [str(command)]


def _environment() -> dict[str, str]:
    extra = {key: os.environ[key] for key in _PASSED_THROUGH if key in os.environ}
    return child_environment(extra)


def _tail(text: str) -> str:
    """The useful part of Slidev's output: its error lines, or else the last lines.

    Each error line keeps the two lines after it, where tools put the cause.
    Colors and stack frames are dropped.
    """
    lines = [
        line.rstrip()
        for line in _ANSI.sub("", text).strip().splitlines()
        if line.strip() and not _STACK.match(line)
    ]
    picked: list[str] = []
    for index, line in enumerate(lines):
        if _ERROR.search(line):
            for item in lines[index : index + 3]:
                if item not in picked:
                    picked.append(item)
    return "\n".join(picked[:8] if picked else lines[-_TAIL_LINES:])


def _run(command: list[str], directory: Path, timeout: float) -> str | None:
    try:
        result = run_process(command, cwd=directory, timeout=timeout, env=_environment())
    except LaunchError as error:
        raise SlidevMissing(str(error)) from None
    if result.timed_out:
        return f"timed out after {timeout:g} seconds"
    if result.returncode != 0:
        output = _tail(result.stderr + "\n" + result.stdout) or "no output"
        return f"exited with code {result.returncode}:\n{output}"
    return None


def deck_location(directory: Path, deck_file: str) -> tuple[Path, str]:
    """Where Slidev runs for a deck, and the entry file it is given.

    Slidev treats the folder of the entry file as the deck's root, which holds
    its ``public/`` folder and is what ``@/`` means. A deck in a subfolder,
    such as ``theme/day-01.md``, therefore runs from that subfolder, with the
    Slidev command still taken from ``directory``.
    """
    path = directory / deck_file
    return path.parent, path.name


def _folder_size(folder: Path) -> int:
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())


def build_site(
    directory: Path, deck_file: str, target: Path, timeout: float = DEFAULT_TIMEOUT
) -> Output:
    """Build one deck as a static site into ``target``, replacing an earlier build."""
    command = slidev_command(directory)
    cwd, entry = deck_location(directory, deck_file)
    staging = (target.parent / f".{target.name}.building").resolve()
    shutil.rmtree(staging, ignore_errors=True)
    staging.parent.mkdir(parents=True, exist_ok=True)
    error = _run([*command, "build", entry, "--out", str(staging)], cwd, timeout)
    index = staging / "index.html"
    if error is None and not (index.is_file() and index.stat().st_size > 0):
        error = "the build finished but wrote no index.html"
    if error is not None:
        shutil.rmtree(staging, ignore_errors=True)
        return Output(None, error=error)
    shutil.rmtree(target, ignore_errors=True)
    staging.rename(target)
    return Output(target, _folder_size(target))


def export_pdf(
    directory: Path,
    deck_file: str,
    target: Path,
    timeout: float = DEFAULT_TIMEOUT,
    with_clicks: bool = False,
) -> Output:
    """Export one deck to ``target``, a PDF, replacing an earlier export.

    With ``with_clicks`` every click step gets its own page, since a PDF has
    no animation.
    """
    command = slidev_command(directory)
    cwd, entry = deck_location(directory, deck_file)
    staging = (target.parent / f".{target.stem}.partial.pdf").resolve()
    staging.unlink(missing_ok=True)
    staging.parent.mkdir(parents=True, exist_ok=True)
    arguments = [*command, "export", entry, "--format", "pdf", "--output", str(staging)]
    if with_clicks:
        arguments.append("--with-clicks")
    error = _run(arguments, cwd, timeout)
    if error is not None and not error.startswith("timed out"):
        # Vite can find a dependency mid-export and reload the page, which
        # stops the export. A second run starts with it already bundled.
        staging.unlink(missing_ok=True)
        error = _run(arguments, cwd, timeout)
    if error is None:
        if not staging.is_file() or staging.stat().st_size == 0:
            error = "the export finished but wrote no PDF"
        else:
            with staging.open("rb") as handle:
                if handle.read(5) != b"%PDF-":
                    error = "the export wrote a file that is not a PDF"
    if error is not None:
        staging.unlink(missing_ok=True)
        return Output(None, error=error)
    os.replace(staging, target)
    return Output(target, target.stat().st_size)
