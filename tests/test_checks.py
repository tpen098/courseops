"""Static checks against the fixture courses and focused edge cases."""

import os
import subprocess
from collections import Counter

import pytest
from cli import COURSES

from courseops.checks.references import markdown_links
from courseops.checks.runner import CheckOptions, run_check
from courseops.models.result import ExitCode

EXPECTED = {
    "python-only": {},
    "with-slides": {},
    "zip-solutions": {},
    "advanced-patterns": {},
    "numbered-modules": {"ST005": 2},
    "duplicate-module-ids": {"ST004": 1},
    "missing-module": {"ST001": 1, "ST002": 1},
    "invalid-config": {"CF001": 1},
    "invalid-references": {"CF002": 1, "CR002": 2, "MD001": 1, "AS001": 1, "EX001": 1},
    "bad-examples": {"PY001": 1},
    "solution-storage": {"EX003": 2},
    "unsafe-archives": {"EX003": 5},
    "broken-slides": {"SL003": 5},
    "student-export": {},
}


def check(root, **options):
    return run_check(CheckOptions(root=root, **options))


def rules(result):
    return Counter(d.rule for d in result.active())


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_fixture_course_reports_exactly_its_expected_rules(name):
    assert rules(check(COURSES / name)) == Counter(EXPECTED[name])


def test_every_fixture_course_is_covered():
    assert set(EXPECTED) == {p.name for p in COURSES.iterdir() if p.is_dir()}


def test_valid_suppression_is_listed_and_applied():
    result = check(COURSES / "invalid-references")
    suppressed = [d for d in result.diagnostics if d.suppressed]
    assert [(d.rule, d.module) for d in suppressed] == [("CR001", "functions")]
    assert sorted(count for count in result.suppressions.values()) == [1]


def test_diagnostics_point_at_lines():
    result = check(COURSES / "invalid-references")
    lines = {d.rule: d.line for d in result.active()}
    assert lines["MD001"] == 3 and lines["AS001"] == 5 and lines["EX001"] == 16


def test_check_does_not_run_code_or_change_files(fixture_copy):
    root = fixture_copy("python-only")
    marker = root / "ran.txt"
    script = root / "modules" / "introduction" / "notes" / "greeting.py"
    script.write_text(f"open({str(marker)!r}, 'w').write('ran')\n", encoding="utf-8")
    before = {p: p.stat().st_mtime_ns for p in root.rglob("*")}
    assert check(root).exit_code is ExitCode.OK
    assert not marker.exists()
    assert {p: p.stat().st_mtime_ns for p in root.rglob("*")} == before


def test_declared_syntax_error_passes_and_reports_py005_once_fixed(fixture_copy):
    root = fixture_copy("bad-examples")
    notes = root / "modules" / "errors" / "notes"
    (notes / "undeclared_syntax.py").write_text("x = 1\n", encoding="utf-8")
    assert check(root).exit_code is ExitCode.OK
    (notes / "intended_syntax.py").write_text("print('fixed')\n", encoding="utf-8")
    result = check(root)
    assert [(d.rule, d.item) for d in result.active()] == [("PY005", "intended-syntax")]


def test_scoped_suppression_and_escalation(fixture_copy):
    root = fixture_copy("numbered-modules")
    assert check(root, warnings_as_errors=True).exit_code is ExitCode.FAILED
    manifest = root / "course.yaml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + "\nchecks:\n  warnings_as_errors: true\n  ignore:\n"
        + "    - rule: ST005\n      path: modules/\n      reason: Renumbering later.\n",
        encoding="utf-8",
    )
    result = check(root)
    assert result.exit_code is ExitCode.OK
    assert rules(result) == Counter()


def test_schema_errors_cannot_be_suppressed(fixture_copy):
    root = fixture_copy("python-only")
    module = root / "modules" / "functions" / "module.yaml"
    module.write_text(module.read_text(encoding="utf-8") + "extra: 1\n", encoding="utf-8")
    manifest = root / "course.yaml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + "checks:\n  ignore:\n    - rule: CF001\n      path: modules/\n      reason: no.\n",
        encoding="utf-8",
    )
    result = check(root)
    assert result.exit_code is ExitCode.INVALID
    assert rules(result) == Counter({"CF001": 1, "CF002": 1})


def test_symlinked_file_outside_the_course_is_st006(fixture_copy, tmp_path):
    root = fixture_copy("python-only")
    outside = tmp_path / "outside.py"
    outside.write_text("x = 1\n", encoding="utf-8")
    starter = root / "modules" / "introduction" / "exercises" / "rectangle_area.py"
    starter.unlink()
    try:
        os.symlink(outside, starter)
    except OSError:
        pytest.skip("symlinks unavailable")
    result = check(root)
    assert rules(result) == Counter({"ST006": 1})


def test_module_selection_keeps_cross_module_rules():
    result = check(COURSES / "invalid-references", modules=("basics",))
    assert result.modules == ["basics"]
    assert rules(result) == Counter({"CF002": 1, "CR002": 2})


def git(root, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


def test_changed_limits_module_checks_to_changed_modules(fixture_copy):
    root = fixture_copy("python-only")
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "start")
    for module in ("introduction", "functions"):
        with open(root / "modules" / module / "notes" / "extra.md", "w", encoding="utf-8") as f:
            f.write("[missing](missing.md)\n")
    git(root, "add", "modules/introduction")
    git(root, "commit", "-qm", "introduction")
    since_start = check(root, changed=True, since="HEAD~1")
    assert since_start.modules == ["introduction", "functions"]
    assert rules(since_start) == Counter({"MD001": 2})
    untracked_only = check(root, changed=True)
    assert untracked_only.modules == ["functions"]
    bad_ref = check(root, changed=True, since="no-such-ref")
    assert bad_ref.exit_code is ExitCode.INVALID


def test_changed_outside_git_is_invalid(fixture_copy, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    result = check(fixture_copy("python-only"), changed=True)
    assert result.exit_code is ExitCode.INVALID
    assert "Git repository" in result.invalid


def test_markdown_links_skip_code_web_links_and_anchors():
    text = "\n".join(
        [
            "[a](a.py 'title') ![i](img/x.png) `[c](code.md)`",
            "```",
            "[fenced](f.md)",
            "```",
            "[ref]: ref.md",
        ]
    )
    assert list(markdown_links(text)) == [
        (1, False, "a.py"),
        (1, True, "img/x.png"),
        (5, False, "ref.md"),
    ]


def test_links_to_generated_student_files_pass(fixture_copy):
    slides = fixture_copy("with-slides")
    with open(slides / "README.md", "a", encoding="utf-8") as f:
        f.write("\n[Contents](CONTENTS.md), [PDF](slides/basics.pdf), [other](slides/other.pdf)\n")
    assert [(d.rule, d.message) for d in check(slides).diagnostics] == [
        ("MD001", "link 'slides/other.pdf' points to a file that does not exist")
    ]
    export = fixture_copy("student-export")
    with open(export / "README.md", "a", encoding="utf-8") as f:
        f.write("\n[Solutions](modules/basics/solution.zip)\n")
    with open(export / "modules/basics/notes/extra.md", "w", encoding="utf-8") as f:
        f.write("[Solutions](../solution.zip) and [slides](../../../slides/basics.pdf)\n")
    found = [(d.rule, d.path, d.line) for d in check(export).diagnostics]
    assert found == [("MD001", "modules/basics/notes/extra.md", 1)]
