"""The rule registry: every diagnostic's ID, default severity and explanation.

Rule IDs are permanent once released. Never reuse or renumber one.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..models.diagnostics import Diagnostic, Severity


@dataclass(frozen=True)
class Rule:
    id: str
    severity: Severity
    title: str
    explanation: str
    remediation: str
    example: str
    suppressible: bool = True


E, W = Severity.ERROR, Severity.WARNING

_RULES = [
    Rule(
        "ST001",
        E,
        "Declared module folder missing",
        "course.yaml lists a module ID, but no folder under modules/ resolves to it.",
        "Create the folder (optionally with an order prefix such as 01-) or remove the ID.",
        "modules:\n  - loops      # needs modules/loops/ or modules/02-loops/",
    ),
    Rule(
        "ST002",
        W,
        "Undeclared module folder",
        "A folder under modules/ is not listed in course.yaml, so it is not part of the course.",
        "Add its ID to the modules list in course.yaml, or move the folder out of modules/.",
        "modules/stray/  ->  add 'stray' to modules in course.yaml",
    ),
    Rule(
        "ST003",
        E,
        "Required repository file missing",
        "The course needs a README.md at its root and a module.yaml in every module folder.",
        "Create the missing file.",
        "modules/loops/module.yaml:\n  title: Loops\n  duration: 60",
    ),
    Rule(
        "ST004",
        E,
        "Two module folders resolve to the same ID",
        "A module ID is the folder name without its order prefix, so 01-basics and basics "
        "are both 'basics'. course.yaml cannot tell which one it means.",
        "Rename or remove one of the folders.",
        "modules/01-basics/ and modules/basics/  ->  keep one",
    ),
    Rule(
        "ST005",
        W,
        "Order prefixes disagree with course.yaml",
        "Folder prefixes only sort folders in file browsers; course.yaml sets the order. "
        "When they disagree, students browsing the files see a different order.",
        "Renumber the folders to match the order in course.yaml.",
        "modules: [intro, loops]  ->  01-intro, 02-loops",
    ),
    Rule(
        "ST006",
        E,
        "Path resolves outside the course",
        "A declared path or module folder is a symbolic link, or leads through one, to a "
        "place outside the course or module folder. Checks never follow it.",
        "Replace the link with the real file or folder inside the course.",
        "notes/data.csv -> /home/me/data.csv  ->  copy the file into notes/",
        suppressible=False,
    ),
    Rule(
        "CF001",
        E,
        "Invalid manifest",
        "course.yaml or a module.yaml does not match schema version 1: invalid YAML, a "
        "duplicate or unknown key, a wrong type, a missing required key or an unsupported "
        "version.",
        "Fix the key named in the message. Run 'course explain CF001' for the schema basics.",
        "version: 1\ncourse:\n  id: my-course\n  name: My Course\n  language: python\n"
        "modules:\n  - introduction",
        suppressible=False,
    ),
    Rule(
        "CF002",
        E,
        "Invalid suppression",
        "An entry under checks.ignore names an unknown or unsuppressible rule, has an "
        "invalid path or no reason. The entry is not applied.",
        "Use an existing rule ID, a relative path inside the course and a nonempty reason.",
        "checks:\n  ignore:\n    - rule: CR001\n      path: modules/review/\n"
        "      reason: Review has no new objectives.",
        suppressible=False,
    ),
    Rule(
        "CR001",
        W,
        "No learning objectives",
        "The module declares no objectives, so the course index cannot say what it teaches.",
        "Add one or more objectives to module.yaml.",
        "objectives:\n  - Write a for loop.",
    ),
    Rule(
        "CR002",
        E,
        "Invalid prerequisite",
        "A prerequisite must be a declared module that comes earlier in course.yaml, and "
        "prerequisites must not form a cycle.",
        "Fix the ID, reorder the modules or remove the prerequisite.",
        "modules: [basics, loops]\n# modules/loops/module.yaml\nprerequisites: [basics]",
    ),
    Rule(
        "MD001",
        E,
        "Broken local Markdown link",
        "A Markdown link points to a file that does not exist or lies outside the course. "
        "Web links and in-page anchors are not checked. Links to files that course export "
        "generates for students, such as CONTENTS.md, slides/<deck>.pdf and a module's "
        "solution.zip, pass.",
        "Fix the link target or add the missing file.",
        "[greeting.py](greeting.py)  ->  notes/greeting.py must exist",
    ),
    Rule(
        "AS001",
        E,
        "Referenced asset missing",
        "A Markdown image or a declared fixture file does not exist.",
        "Add the asset or fix its path.",
        "![Flow](../assets/flow.svg)  ->  assets/flow.svg must exist",
    ),
    Rule(
        "AS002",
        W,
        "Possibly unused asset",
        "An asset is not referenced anywhere the checker can see. Code can still load it at "
        "run time, so this is only a candidate.",
        "Remove the asset or suppress the warning with a reason.",
        "checks:\n  ignore:\n    - rule: AS002\n      path: modules/intro/assets/\n"
        "      reason: Loaded by the examples.",
    ),
    Rule(
        "EX001",
        E,
        "Declared file missing",
        "An example file or folder, an exercise starter, target, solution or test named in "
        "module.yaml does not exist. Within one exercise, the starter and solutions must "
        "all be files or all be folders.",
        "Create the file or fix the path in module.yaml.",
        "solutions:\n  - solutions/rectangle_area.py   # must exist",
    ),
    Rule(
        "EX002",
        E,
        "Reference solution fails assessment",
        "A declared solution does not pass the exercise's tests. Each alternative is "
        "assessed on its own.",
        "Fix the solution or the tests.",
        "course test --exercise functions/rectangle-area",
    ),
    Rule(
        "EX003",
        E,
        "Solution storage invalid or unsafe",
        "A module keeps solutions in a solutions/ folder or a solution.zip, never both. An "
        "archive must be safe to stage: no absolute or climbing paths, links, duplicate or "
        "encrypted entries, or entries that expand too far, and its entries sit at the top "
        "of the archive, relative to the solutions folder.",
        "Keep one storage format and rebuild the archive from the solutions folder, with "
        "paths such as rectangle_area.py rather than solution/rectangle_area.py.",
        "cd modules/functions/solutions && zip -r ../solution.zip .",
        suppressible=False,
    ),
    Rule(
        "PY001",
        E,
        "Invalid Python syntax",
        "A Python file in notes, exercises, solutions or tests does not parse. Checking "
        "syntax compiles the file; it never runs it.",
        "Fix the syntax, or declare 'syntax_error: true' if the file is broken on purpose.",
        "examples:\n  - id: missing-colon\n    file: notes/missing_colon.py\n"
        "    syntax_error: true",
    ),
    Rule(
        "PY002",
        E,
        "Example output differs from expectation",
        "Running an example gave a different output, exit code or exception than declared.",
        "Fix the example or its expectation.",
        'stdout: "Hello, Ada!\\n"',
    ),
    Rule(
        "PY003",
        E,
        "AST rule violated",
        "A solution breaks one of the exercise's AST rules.",
        "Change the solution or the rule.",
        "ast:\n  - require: For\n    scope: total\n    message: Use a for loop.",
    ),
    Rule(
        "PY004",
        E,
        "Timed out",
        "An example or assessment ran longer than its timeout.",
        "Fix the endless loop or raise 'timeout' for slow cases.",
        "timeout: 10",
    ),
    Rule(
        "PY005",
        E,
        "Declared syntax error parses",
        "A file marked 'syntax_error: true' compiles, so the intended mistake is gone.",
        "Restore the mistake, or remove 'syntax_error: true' if the file is now meant to run.",
        "examples:\n  - id: missing-colon\n    file: notes/missing_colon.py\n"
        "    syntax_error: true   # the file must not parse",
    ),
    Rule(
        "SL001",
        E,
        "Presentation source or build invalid",
        "A deck file is missing, covers an undeclared module, or fails to build.",
        "Fix the deck entry in course.yaml or the deck source.",
        "decks:\n  - id: basics\n    file: basics.md   # slides/basics.md must exist",
    ),
    Rule(
        "SL002",
        W,
        "Probable slide overflow",
        "Content appears to extend beyond the slide canvas.",
        "Shorten or split the slide, or suppress with a reason if intended.",
        "Split a long code block across two slides.",
    ),
    Rule(
        "SL003",
        E,
        "Missing slide asset",
        "A deck references an image, part or code file that does not exist.",
        "Add the file or fix the reference.",
        "![Diagram](/images/diagram.svg)  ->  slides/public/images/diagram.svg",
    ),
    Rule(
        "DS001",
        E,
        "Invalid or unsafe distribution contents",
        "Student material would include something unsafe or private, or a generated "
        "artifact is missing or invalid.",
        "Move private files out of student-facing folders or fix the distribution settings.",
        "distribution:\n  include_root:\n    - README.md",
    ),
    Rule(
        "DS002",
        W,
        "File left out of the student export",
        "A file in a student-facing folder is never shipped (a key file, manifest, export "
        "archive or symbolic link), or a generated file replaces a file of the same name.",
        "Move the file out of notes/, exercises/ and assets/, or rename it.",
        "modules/intro/notes/id_rsa  ->  keep keys out of the course",
    ),
]

RULES: dict[str, Rule] = {rule.id: rule for rule in _RULES}


def get_rule(rule_id: str) -> Rule | None:
    """Return the rule with this ID, ignoring case, or None."""
    return RULES.get(rule_id.strip().upper())


def diagnostic(rule_id: str, message: str, **fields: object) -> Diagnostic:
    """Create a diagnostic with the rule's default severity."""
    return Diagnostic(rule_id, RULES[rule_id].severity, message, **fields)  # type: ignore[arg-type]


def rules_markdown() -> str:
    """Every rule as one Markdown document, for ``docs/reference/rules.md``."""
    parts = [
        "# Rules\n",
        "Every diagnostic has a permanent rule ID. Generated by `course explain --all`;\n"
        "do not edit by hand.\n",
        "| Rule | Severity | Title | Can be suppressed |",
        "| --- | --- | --- | --- |",
    ]
    parts += [
        f"| [{r.id}](#{r.id.lower()}) | {r.severity.value} | {r.title} | "
        f"{'yes' if r.suppressible else 'no'} |"
        for r in RULES.values()
    ]
    for rule in RULES.values():
        parts += [
            "",
            f"## {rule.id}",
            "",
            f"**{rule.title}.** {rule.explanation}",
            "",
            f"Fix: {rule.remediation}",
            "",
            "```text",
            rule.example,
            "```",
        ]
    return "\n".join(parts) + "\n"
