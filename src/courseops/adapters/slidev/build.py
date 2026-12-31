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
import subprocess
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
_PDF_DATE = re.compile(rb"(/(?:CreationDate|ModDate)\s*\(D:)(\d{4,14})")
_PDF_ID = re.compile(rb"(/ID\s*\[\s*<)([0-9A-Fa-f]+)(>\s*<)([0-9A-Fa-f]+)(>)")
_FIXED_DATE = b"19800101000000"
QPDF_TIMEOUT = 300.0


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


def make_reproducible(data: bytes) -> bytes:
    """Fix the dates and file ID a PDF writer stamps, keeping every byte offset.

    Each value is replaced by one of the same length, so the cross-reference
    table stays valid, and the same deck gives the same bytes on every export.
    """
    data = _PDF_DATE.sub(lambda m: m.group(1) + _FIXED_DATE[: len(m.group(2))], data)
    return _PDF_ID.sub(
        lambda m: (
            m.group(1) + b"0" * len(m.group(2)) + m.group(3) + b"0" * len(m.group(4)) + m.group(5)
        ),
        data,
    )


def _qpdf(qpdf: str, arguments: list[str]) -> bool:
    try:
        done = subprocess.run(
            [qpdf, *arguments], capture_output=True, timeout=QPDF_TIMEOUT, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode in (0, 3)  # 3: warnings, with a usable file


def _rewrite(path: Path) -> None:
    """Make the PDF reproducible and smaller with qpdf, when it is installed.

    Slidev's PDF writer keeps the export date in a compressed object stream,
    so qpdf first writes the objects out plainly, the dates are fixed there,
    and qpdf packs it again with an ID taken from the content. The pass is
    lossless: text stays selectable and pages look the same. If a step fails,
    the export is kept as it was.
    """
    qpdf = shutil.which("qpdf")
    if qpdf is None:
        return
    # Ubuntu's AppArmor profile for qpdf only lets it write files named .pdf.
    plain = path.with_name(path.stem + ".plain.pdf")
    packed = path.with_name(path.stem + ".packed.pdf")
    try:
        if not _qpdf(qpdf, ["--object-streams=disable", str(path), str(plain)]):
            return
        plain.write_bytes(make_reproducible(plain.read_bytes()))
        arguments = [
            "--deterministic-id",
            "--object-streams=generate",
            "--compression-level=9",
            "--recompress-flate",
            str(plain),
            str(packed),
        ]
        if _qpdf(qpdf, arguments) and packed.is_file() and packed.stat().st_size > 0:
            os.replace(packed, path)
    finally:
        plain.unlink(missing_ok=True)
        packed.unlink(missing_ok=True)


def export_pdf(
    directory: Path,
    deck_file: str,
    target: Path,
    timeout: float = DEFAULT_TIMEOUT,
    with_clicks: bool = False,
) -> Output:
    """Export one deck to ``target``, a PDF, replacing an earlier export.

    With ``with_clicks`` every click step gets its own page, since a PDF has
    no animation. When qpdf is installed, the PDF's dates and ID are fixed,
    so an unchanged deck exports to the same bytes, and the file is packed
    smaller; without it, only dates written outside compressed streams are.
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
    staging.write_bytes(make_reproducible(staging.read_bytes()))
    _rewrite(staging)
    os.replace(staging, target)
    return Output(target, target.stat().st_size)
