"""``course migrate --dry-run``: read an existing course and list what must change.

Nothing here writes. Each finding says what to do and whether the toolkit can
derive it (``translate``) or the author must decide (``manual``).
"""

from __future__ import annotations

import ast
import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..discovery.inventory import MODULE_MANIFEST, MODULES_DIR, ROOT_MANIFEST
from ..storage.solutions import SOLUTION_ZIP, SOLUTIONS_DIR

_DAY = re.compile(r"^(?:day|week|module|lesson|unit|part)[-_]?(\d+)$", re.IGNORECASE)
_PREFIXED = re.compile(r"^(\d+)[-_]([a-z0-9]+(?:[-_][a-z0-9]+)*)$", re.IGNORECASE)
_ALTERNATE = re.compile(r"^(.+)_v\d+\.py$")
_CONTENT = ("notes", "exercise", "exercises", "solution", SOLUTIONS_DIR, SOLUTION_ZIP, "tests")
_SKIP = {"slides", "scripts", "docs", "dist", "tests", "node_modules", MODULES_DIR}


@dataclass
class Report:
    renames: list[dict[str, str]] = field(default_factory=list)
    manifests: list[dict[str, Any]] = field(default_factory=list)
    repacks: list[dict[str, str]] = field(default_factory=list)
    translations: list[dict[str, str]] = field(default_factory=list)
    manual: list[dict[str, str]] = field(default_factory=list)
    deletions: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "renames": self.renames,
            "manifests": self.manifests,
            "repacks": self.repacks,
            "translations": self.translations,
            "manual": self.manual,
            "deletions": self.deletions,
        }


@dataclass(frozen=True)
class LegacyModule:
    folder: Path
    number: int | None
    slug: str | None  # None when the folder name says nothing about the topic
    group: str | None = None  # the folder that holds it, such as ``bonus``


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _topic_from_pdf(folder: Path) -> str | None:
    """``day_03_functions.pdf`` names the topic of ``day_03``."""
    for pdf in sorted(folder.glob("*.pdf")):
        rest = re.sub(rf"^{re.escape(folder.name)}[-_]?", "", pdf.stem, flags=re.IGNORECASE)
        if rest and rest != pdf.stem:
            return _slug(rest) or None
    return None


def _has_content(folder: Path) -> bool:
    return any((folder / name).exists() for name in _CONTENT)


def _subfolders(folder: Path) -> list[Path]:
    return [p for p in sorted(folder.iterdir()) if p.is_dir() and not p.name.startswith(".")]


def _legacy_module(folder: Path, group: str | None = None) -> LegacyModule:
    day = _DAY.match(folder.name)
    prefixed = _PREFIXED.match(folder.name)
    if day:
        return LegacyModule(folder, int(day.group(1)), _topic_from_pdf(folder), group)
    if prefixed:
        return LegacyModule(folder, int(prefixed.group(1)), _slug(prefixed.group(2)), group)
    return LegacyModule(folder, None, _slug(folder.name) or None, group)


def find_modules(root: Path) -> list[LegacyModule]:
    """Return the folders that look like modules, in numeric then name order.

    A folder with no content of its own whose subfolders look like modules,
    such as ``bonus/01_extras``, is a group: its modules come after the others.
    """
    found = []
    candidates = _subfolders(root)
    if (root / MODULES_DIR).is_dir():
        candidates += _subfolders(root / MODULES_DIR)
    for folder in candidates:
        if folder.name in _SKIP:
            continue
        if _has_content(folder):
            found.append(_legacy_module(folder))
            continue
        group = _slug(folder.name)
        for inner in _subfolders(folder):
            if inner.name not in _SKIP and _has_content(inner):
                found.append(_legacy_module(inner, group))
    return sorted(
        found,
        key=lambda m: (
            m.group is not None,
            m.group or "",
            m.number is None,
            m.number or 0,
            m.folder.name,
        ),
    )


def _target(module: LegacyModule) -> str:
    topic = module.slug or "<topic>"
    if module.group:
        return f"{MODULES_DIR}/{module.group}-{topic}"
    prefix = f"{module.number:02d}-" if module.number is not None else ""
    return f"{MODULES_DIR}/{prefix}{topic}"


def _parses(path: Path) -> bool:
    try:
        ast.parse(path.read_bytes(), filename=str(path))
    except (SyntaxError, ValueError):
        return False
    return True


def _module_findings(root: Path, module: LegacyModule, report: Report) -> None:
    folder = module.folder
    shown = folder.relative_to(root).as_posix()
    target = _target(module)
    if shown != target:
        why = "add an order prefix and a topic slug"
        if module.group:
            why = f"move out of {module.folder.parent.name}/ into modules/, named for its group"
        if module.slug is None:
            why = "the folder name says nothing about the topic: choose a slug"
            report.manual.append({"path": shown, "what": why})
        report.renames.append({"from": shown, "to": target, "why": why})
    for old, new in (("exercise", "exercises"), ("solution", SOLUTIONS_DIR)):
        if (folder / old).is_dir() and not (folder / new).exists():
            report.renames.append(
                {"from": f"{shown}/{old}", "to": f"{target}/{new}", "why": "standard folder name"}
            )
    exercises_dir = folder / "exercises" if (folder / "exercises").is_dir() else folder / "exercise"
    starters = sorted(exercises_dir.glob("*.py")) if exercises_dir.is_dir() else []
    folders = (
        sorted(p for p in exercises_dir.iterdir() if p.is_dir()) if exercises_dir.is_dir() else []
    )
    notes = folder / "notes"
    examples = sorted(notes.glob("*.py")) if notes.is_dir() else []
    pytest_notes = sorted(
        p
        for p in (notes.iterdir() if notes.is_dir() else [])
        if p.is_dir() and any(p.glob("test_*.py"))
    )
    report.manifests.append(
        {
            "path": f"{target}/{MODULE_MANIFEST}",
            "examples": len(examples) + len(pytest_notes),
            "exercises": len(starters) + len(folders),
            "needs": "title, duration and objectives",
        }
    )
    for path in [*examples, *starters]:
        if not _parses(path):
            kind = "example" if path in examples else "exercise"
            report.translations.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "to": f"{kind} with 'syntax_error: true'",
                    "why": "does not parse on purpose?",
                }
            )
    for path in pytest_notes:
        report.translations.append(
            {
                "path": path.relative_to(root).as_posix(),
                "to": "a 'pytest' example",
                "why": "a notes folder with tests",
            }
        )
    for path in folders:
        report.translations.append(
            {
                "path": path.relative_to(root).as_posix(),
                "to": "a folder exercise",
                "why": "a starter that is a folder",
            }
        )
    _solutions(root, folder, target, report)
    requirements = folder / "requirements.txt"
    if requirements.is_file():
        report.translations.append(
            {
                "path": requirements.relative_to(root).as_posix(),
                "to": "the module's own requirements.txt",
                "why": "students receive it and the checks workflow installs it",
            }
        )


def _solutions(root: Path, folder: Path, target: Path | str, report: Report) -> None:
    archive = folder / SOLUTION_ZIP
    names: list[str] = []
    if archive.is_file():
        try:
            with zipfile.ZipFile(archive) as opened:
                names = [n for n in opened.namelist() if not n.endswith("/")]
        except zipfile.BadZipFile:
            report.manual.append(
                {"path": archive.relative_to(root).as_posix(), "what": "not a readable ZIP"}
            )
            return
        tops = {n.split("/", 1)[0] for n in names}
        if len(tops) == 1 and all("/" in n for n in names):
            top = tops.pop()
            report.repacks.append(
                {
                    "path": archive.relative_to(root).as_posix(),
                    "what": f"move the entries out of the '{top}/' folder to the archive root",
                }
            )
            names = [n.split("/", 1)[1] for n in names]
    else:
        for name in ("solution", SOLUTIONS_DIR):
            base = folder / name
            if base.is_dir():
                names = [p.relative_to(base).as_posix() for p in base.rglob("*.py")]
    for name in sorted(names):
        alternate = _ALTERNATE.match(Path(name).name)
        if alternate:
            report.translations.append(
                {
                    "path": f"{target}/{SOLUTIONS_DIR}/{name}",
                    "to": f"an alternative solution of {alternate.group(1)}.py",
                    "why": "a _vN file beside the main solution",
                }
            )


def _harness(root: Path, report: Report) -> None:
    programs = root / "tests" / "programs.json"
    if programs.is_file():
        try:
            entries = json.loads(programs.read_text(encoding="utf-8"))
        except ValueError:
            entries = None
        if not isinstance(entries, list):
            report.manual.append({"path": "tests/programs.json", "what": "not a list of programs"})
        else:
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                file = str(entry.get("file") or entry.get("path") or "?")
                if "/solution" in file and "same_as" not in entry:
                    report.manual.append(
                        {"path": file, "what": "solutions are assessed by tests: write one"}
                    )
                elif "same_as" in entry:
                    report.manual.append(
                        {
                            "path": file,
                            "what": "'same_as' has no equivalent: share the tests instead",
                        }
                    )
                elif entry.get("fails"):
                    report.manual.append(
                        {
                            "path": file,
                            "what": "expected to fail: run it and declare 'raises:' with its type",
                        }
                    )
                elif "stdin" in entry:
                    report.translations.append(
                        {
                            "path": file,
                            "to": "an example with 'stdin'",
                            "why": "tests/programs.json",
                        }
                    )
                else:
                    report.translations.append(
                        {"path": file, "to": "an example that runs", "why": "tests/programs.json"}
                    )
    for script in sorted((root / "scripts").glob("*.py")) if (root / "scripts").is_dir() else []:
        expected = _expected_errors(script)
        if expected is None:
            continue
        for file, error in sorted(expected.items()):
            report.translations.append(
                {
                    "path": file,
                    "to": f"an example with 'raises: {error}'",
                    "why": f"EXPECTED_ERRORS in {script.relative_to(root).as_posix()}",
                }
            )


def _expected_errors(script: Path) -> dict[str, str] | None:
    try:
        tree = ast.parse(script.read_bytes())
    except (SyntaxError, ValueError):
        return None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "EXPECTED_ERRORS" for t in node.targets
        ):
            try:
                value = ast.literal_eval(node.value)
            except ValueError:
                return None
            if isinstance(value, dict):
                return {str(k): str(v) for k, v in value.items()}
    return None


_NOT_DECKS = {"node_modules", "public", "components", "layouts", "styles", "setup", "dist"}


def _is_deck(path: Path, *, nested: bool) -> bool:
    """A deck is a Markdown file that is not a document about the folder.

    Files named in capitals, such as ``README.md`` or ``AGENTS.md``, are
    documentation. One folder down, only files that open with Slidev
    frontmatter count, so slide parts and notes are left out.
    """
    if path.stem.isupper():
        return False
    if not nested:
        return True
    try:
        with path.open(encoding="utf-8") as handle:
            return handle.readline().strip() == "---"
    except (OSError, UnicodeDecodeError):
        return False


def find_decks(slides: Path) -> list[str]:
    """Return deck files relative to ``slides``, at its top or one folder down."""
    decks = [p.name for p in sorted(slides.glob("*.md")) if _is_deck(p, nested=False)]
    for folder in sorted(p for p in slides.iterdir() if p.is_dir()):
        if folder.name in _NOT_DECKS or folder.name.startswith("."):
            continue
        decks += [
            f"{folder.name}/{p.name}"
            for p in sorted(folder.glob("*.md"))
            if _is_deck(p, nested=True)
        ]
    return decks


def migration_report(root: Path) -> dict[str, Any]:
    """Return the migration plan for the repository at ``root``. Writes nothing."""
    report = Report()
    modules = find_modules(root)
    if not (root / ROOT_MANIFEST).is_file():
        report.manifests.insert(
            0,
            {
                "path": ROOT_MANIFEST,
                "modules": [_target(m).split("/", 1)[1] for m in modules],
                "needs": "course id and name; module IDs in teaching order",
            },
        )
    if not (root / "README.md").is_file():
        report.manual.append({"path": "README.md", "what": "write the root README"})
    for module in modules:
        _module_findings(root, module, report)
    _harness(root, report)
    for pdf in sorted(root.rglob("*.pdf")):
        relative = pdf.relative_to(root)
        if relative.parts[0] in ("dist", "node_modules") or relative.parts[0].startswith("."):
            continue
        report.deletions.append(
            {
                "path": relative.as_posix(),
                "why": "PDFs are built by CI and synced to the student repository; delete once "
                "the delivery workflow runs",
            }
        )
    slides = root / "slides"
    if slides.is_dir() and not (root / ROOT_MANIFEST).is_file():
        decks = find_decks(slides)
        report.translations.append(
            {
                "path": "slides/",
                "to": f"presentations.decks: {', '.join(decks) or 'none found'}",
                "why": "a Slidev project",
            }
        )
    return {"modules": len(modules), **report.as_dict()}
