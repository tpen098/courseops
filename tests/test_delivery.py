"""The delivery workflow that ``course init`` writes, run as far as possible offline."""

import json
import os
import shutil
import subprocess
import sys

import pytest
import yaml
from cli import COURSES, run

from courseops.scaffolding import templates

WORKFLOW = yaml.safe_load(templates.DELIVERY_WORKFLOW.format(source=templates.TOOL_SOURCE))
STEPS = {step.get("name", step.get("uses")): step for step in WORKFLOW["jobs"]["deliver"]["steps"]}
posix_only = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("git") is None, reason="runs the bash step with git"
)


def test_runs_on_push_to_main_and_skips_slide_steps_without_presentations():
    assert WORKFLOW[True]["push"]["branches"] == ["main"]  # YAML reads "on" as True
    for name in ("actions/setup-node@v5", "Install the slide tooling"):
        assert STEPS[name]["if"] == "steps.course.outputs.slides == 'true'"
    # course export refuses a target inside the course, so the two checkouts sit side by side
    assert WORKFLOW["jobs"]["deliver"]["defaults"]["run"]["working-directory"] == "source"
    checkouts = [s for s in WORKFLOW["jobs"]["deliver"]["steps"] if "checkout" in s.get("uses", "")]
    assert [c["with"]["path"] for c in checkouts] == ["source", "student"]
    assert "course export --to ../student" in STEPS["Export and sync the student files"]["run"]
    assert STEPS["Open the delivery pull request"]["working-directory"] == "student"
    assert STEPS["Install the slide tooling"]["working-directory"].startswith("source/")


@pytest.mark.parametrize(
    ("course", "expected"),
    [
        ("python-only", {"slides": "false", "slides_dir": "", "student_repo": ""}),
        ("with-slides", {"slides": "true", "slides_dir": "slides", "student_repo": ""}),
    ],
)
def test_reading_the_course_finds_slides_and_the_student_repo(tmp_path, course, expected):
    info = run("info", "--root", str(COURSES / course), "--format", "json").stdout
    (tmp_path / "course.json").write_text(info, encoding="utf-8")
    script = STEPS["Read the course"]["run"].split("<<'PY'\n", 1)[1].rsplit("PY\n", 1)[0]
    out = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path / "course.json")],
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    assert dict(line.split("=", 1) for line in out.splitlines()) == expected


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def student(tmp_path):
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    clone = tmp_path / "student"
    git(tmp_path, "clone", "-q", str(origin), str(clone))
    git(clone, "switch", "-q", "-c", "main")
    (clone / "slides").mkdir()
    (clone / "slides/basics.pdf").write_bytes(b"%PDF-old")
    (clone / "README.md").write_text("old\n", encoding="utf-8")
    (clone / ".course-sync.json").write_text("{}\n", encoding="utf-8")
    git(clone, "add", "-A")
    git(clone, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "init")
    git(clone, "push", "-q", "origin", "main")
    fakes = tmp_path / "bin"
    fakes.mkdir()
    gh = fakes / "gh"
    gh.write_text(
        f"#!{sys.executable}\nimport json, sys\n"
        f"open({str(tmp_path / 'gh.log')!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "if sys.argv[1:3] == ['pr', 'create']:\n    print('https://github.com/o/s/pull/7')\n",
        encoding="utf-8",
    )
    gh.chmod(0o755)
    return clone, tmp_path


def deliver(clone, tmp_path, auto="true"):
    env = {
        **os.environ,
        "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "GITHUB_SHA": "0123456789abcdef",
        "GITHUB_REPOSITORY": "owner/course-slides",
        "AUTO_MERGE_PDFS": auto,
        "GH_TOKEN": "unused",
    }
    script = STEPS["Open the delivery pull request"]["run"]
    subprocess.run(["bash", "-c", script], cwd=clone, env=env, check=True, capture_output=True)
    log = tmp_path / "gh.log"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


@posix_only
def test_pdf_only_delivery_merges_itself(student):
    clone, tmp_path = student
    (clone / "slides/basics.pdf").write_bytes(b"%PDF-new")
    (clone / ".course-sync.json").write_text('{"files": {}}\n', encoding="utf-8")
    calls = deliver(clone, tmp_path)
    assert calls[0][:2] == ["pr", "create"]
    assert calls[1] == [
        "pr",
        "merge",
        "https://github.com/o/s/pull/7",
        "--squash",
        "--delete-branch",
    ]


@posix_only
def test_other_student_changes_wait_for_review(student):
    clone, tmp_path = student
    (clone / "slides/basics.pdf").write_bytes(b"%PDF-new")
    (clone / "README.md").write_text("new\n", encoding="utf-8")
    calls = deliver(clone, tmp_path)
    assert [call[:2] for call in calls] == [["pr", "create"]]


@posix_only
def test_turning_off_auto_merge_leaves_pdf_deliveries_open(student):
    clone, tmp_path = student
    (clone / "slides/basics.pdf").write_bytes(b"%PDF-new")
    assert [call[:2] for call in deliver(clone, tmp_path, auto="false")] == [["pr", "create"]]


@posix_only
def test_no_changes_opens_nothing(student):
    clone, tmp_path = student
    assert deliver(clone, tmp_path) == []


@posix_only
def test_a_long_delivery_with_other_files_waits_for_review(student):
    # Longer than a pipe buffer: a piped grep -q once read it as PDFs only.
    clone, tmp_path = student
    (clone / "slides/basics.pdf").write_bytes(b"%PDF-new")
    notes = clone / "modules" / ("m" * 60)
    notes.mkdir(parents=True)
    for number in range(2000):
        (notes / f"note_{number:04d}_{'x' * 40}.md").write_text("new\n", encoding="utf-8")
    calls = deliver(clone, tmp_path)
    assert [call[:2] for call in calls] == [["pr", "create"]]
