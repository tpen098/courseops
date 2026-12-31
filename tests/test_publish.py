"""``course publish`` against a fake ``gh``: no real repository is ever created."""

import json
import os
import shutil
import subprocess

import pytest
from cli import run
from conftest import install_fake

from courseops.models.result import ExitCode
from courseops.publishing.runner import PublishOptions, Refused, record_student_repo, run_publish

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="publishing needs git")


@pytest.fixture
def gh(tmp_path, monkeypatch):
    """Put the fake gh first on PATH and return a function that reads its state."""
    bin_dir = tmp_path / "bin"
    install_fake(bin_dir, "gh")
    state = tmp_path / "gh-state.json"
    state.write_text(json.dumps({"login": "teacher"}), encoding="utf-8")
    monkeypatch.setenv("FAKE_GH_STATE", str(state))
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    for kind in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{kind}_NAME", "Teacher")
        monkeypatch.setenv(f"GIT_{kind}_EMAIL", "teacher@example.com")

    def read(**changes):
        data = json.loads(state.read_text(encoding="utf-8"))
        if changes:
            data.update(changes)
            state.write_text(json.dumps(data), encoding="utf-8")
        return data

    return read


def publish(root, **options):
    return run_publish(PublishOptions(root=root, **options))


def test_dry_run_changes_nothing_and_needs_no_gh(fixture_copy, tmp_path, monkeypatch):
    root = fixture_copy("python-only")
    monkeypatch.setenv("PATH", str(tmp_path))  # no gh, no git
    before = (root / "course.yaml").read_text(encoding="utf-8")
    result = publish(root, dry_run=True, owner="teacher")
    assert result.exit_code is ExitCode.OK
    assert result.data["author_repo"] == "teacher/python-only-source"
    assert result.data["student_repo"] == "teacher/python-only"
    assert (root / "course.yaml").read_text(encoding="utf-8") == before
    assert not (root / ".git").exists()


def test_missing_gh_exits_3(fixture_copy, tmp_path, monkeypatch):
    root = fixture_copy("python-only")
    monkeypatch.setenv("PATH", str(tmp_path))
    result = publish(root)
    assert result.exit_code is ExitCode.TOOLING
    assert "not installed" in result.tooling


def test_signed_out_gh_exits_3_and_changes_nothing(fixture_copy, gh):
    root = fixture_copy("python-only")
    gh(signed_in=False)
    result = publish(root)
    assert result.exit_code is ExitCode.TOOLING
    assert "gh auth login" in result.tooling
    assert not (root / ".git").exists()
    assert "created" not in gh()


def test_refuses_an_existing_repository_name(fixture_copy, gh):
    root = fixture_copy("python-only")
    gh(existing=["teacher/python-only"])
    before = (root / "course.yaml").read_text(encoding="utf-8")
    result = publish(root)
    assert result.exit_code is ExitCode.INVALID
    assert "already exists" in result.invalid
    assert (root / "course.yaml").read_text(encoding="utf-8") == before
    assert "created" not in gh()


def test_creates_a_private_authoring_and_a_public_student_repository(fixture_copy, gh):
    root = fixture_copy("student-export")
    result = publish(root)
    assert result.exit_code is ExitCode.OK, (result.diagnostics, result.invalid, result.tooling)
    author, student = gh()["created"]
    assert (author["name"], author["visibility"]) == ("teacher/student-export-source", "private")
    assert (student["name"], student["visibility"]) == ("teacher/student-export", "public")
    assert (
        "course.yaml" in author["files"] and "modules/basics/solutions/double.py" in author["files"]
    )
    assert "CONTENTS.md" in student["files"] and "modules/basics/solution.zip" in student["files"]
    assert not [f for f in student["files"] if f.endswith("module.yaml") or "/solutions/" in f]
    assert "student_repo: teacher/student-export" in (root / "course.yaml").read_text("utf-8")
    log = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True)
    assert log.stdout == ""
    assert (
        result.data["secret"]
        == "gh secret set STUDENT_REPO_TOKEN --repo teacher/student-export-source"
    )


def test_custom_names_owner_and_a_private_student_repository(fixture_copy, gh):
    root = fixture_copy("python-only")
    result = publish(
        root, owner="school", author_repo="intro-src", student_repo="intro", student_private=True
    )
    assert result.exit_code is ExitCode.OK
    names = [(r["name"], r["visibility"]) for r in gh()["created"]]
    assert names == [("school/intro-src", "private"), ("school/intro", "private")]


def test_refuses_a_course_that_already_has_a_remote(fixture_copy, gh):
    root = fixture_copy("python-only")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "remote", "add", "origin", "x"], cwd=root, check=True)
    result = publish(root)
    assert result.exit_code is ExitCode.INVALID
    assert "origin" in result.invalid


def test_init_publish_scaffolds_and_publishes(tmp_path, gh):
    result = run("init", str(tmp_path / "demo"), "--publish", "--owner", "teacher")
    assert result.returncode == 0, result.stdout + result.stderr
    assert [r["name"] for r in gh()["created"]] == ["teacher/demo-source", "teacher/demo"]


def test_records_the_student_repository_in_course_yaml(tmp_path):
    manifest = tmp_path / "course.yaml"
    manifest.write_text("version: 1\nmodules:\n  - a\n", encoding="utf-8")
    assert record_student_repo(tmp_path, "o/c")
    assert manifest.read_text(encoding="utf-8").endswith("\ndistribution:\n  student_repo: o/c\n")
    assert not record_student_repo(tmp_path, "o/c")
    with pytest.raises(Refused):
        record_student_repo(tmp_path, "o/other")
    manifest.write_text("distribution:\n  solutions: zip\n\nchecks: {}\n", encoding="utf-8")
    record_student_repo(tmp_path, "o/c")
    assert manifest.read_text(encoding="utf-8") == (
        "distribution:\n  solutions: zip\n  student_repo: o/c\n\nchecks: {}\n"
    )
