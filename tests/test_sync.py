"""``course export --to``: syncing a checked-out student repository."""

import json

import pytest
from cli import run

from courseops.distribution.runner import ExportOptions, run_export
from courseops.distribution.sync import SYNC_MANIFEST
from courseops.models.result import ExitCode


def sync(root, target, dry_run=False):
    return run_export(ExportOptions(root=root, target=target, dry_run=dry_run))


@pytest.fixture
def repos(fixture_copy, tmp_path):
    root = fixture_copy("student-export")
    target = tmp_path / "student-repo"
    target.mkdir()
    (target / ".git").mkdir()
    (target / ".git/HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (target / "LICENSE").write_text("kept\n", encoding="utf-8")
    return root, target


def files(target):
    return sorted(
        p.relative_to(target).as_posix()
        for p in target.rglob("*")
        if p.is_file() and ".git" not in p.parts
    )


def test_sync_writes_the_export_and_keeps_other_files(repos):
    root, target = repos
    result = sync(root, target)
    assert result.exit_code is ExitCode.OK, result.diagnostics
    written = files(target)
    assert "modules/basics/solution.zip" in written
    assert "LICENSE" in written and SYNC_MANIFEST in written
    assert (target / ".git/HEAD").read_text(encoding="utf-8") == "ref: refs/heads/main\n"
    assert not (root / "dist/archives").exists()
    manifest = json.loads((target / SYNC_MANIFEST).read_text(encoding="utf-8"))
    assert "LICENSE" not in manifest["files"]


def test_sync_removes_only_files_it_wrote_earlier(repos):
    root, target = repos
    sync(root, target)
    (root / "modules/loops/notes/loops.md").unlink()
    (target / "modules/loops/notes/mine.md").write_text("student's own\n", encoding="utf-8")
    result = sync(root, target)
    assert result.data["sync"]["remove"] == ["modules/loops/notes/loops.md"]
    assert not (target / "modules/loops/notes/loops.md").exists()
    assert (target / "modules/loops/notes/mine.md").exists()
    assert (target / "LICENSE").exists()


def test_removing_the_last_file_removes_its_empty_folders(repos):
    root, target = repos
    sync(root, target)
    (root / "modules/basics/assets/data.csv").unlink()
    (root / "modules/basics/assets/server.key").unlink()
    sync(root, target)
    assert not (target / "modules/basics/assets").exists()


def test_a_second_sync_of_unchanged_input_writes_nothing(repos):
    root, target = repos
    sync(root, target)
    before = {p: (target / p).read_bytes() for p in files(target)}
    result = sync(root, target)
    assert result.data["sync"]["write"] == []
    assert {p: (target / p).read_bytes() for p in files(target)} == before


def test_dry_run_reports_changes_without_writing(repos):
    root, target = repos
    result = sync(root, target, dry_run=True)
    assert "README.md" in result.data["sync"]["write"]
    assert files(target) == ["LICENSE"]


def test_refuses_a_target_inside_the_authoring_repository(repos):
    root, _ = repos
    inside = root / "student"
    inside.mkdir()
    result = sync(root, inside)
    assert result.exit_code is ExitCode.INVALID
    assert "inside the authoring repository" in result.invalid
    assert sync(root, root.parent).exit_code is ExitCode.INVALID


def test_refuses_a_missing_target_and_the_slides_kind(repos, tmp_path):
    root, target = repos
    assert sync(root, tmp_path / "missing").exit_code is ExitCode.INVALID
    slides = run_export(ExportOptions(root=root, kind="slides", target=target))
    assert slides.exit_code is ExitCode.INVALID


def test_cli_sync(repos):
    root, target = repos
    result = run("export", "--root", str(root), "--to", str(target))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Synced" in result.stdout
    assert (target / "CONTENTS.md").is_file()


def test_refuses_a_sync_manifest_it_cannot_read(repos):
    root, target = repos
    (target / SYNC_MANIFEST).write_text('{"schema_version": 99, "files": {}}', encoding="utf-8")
    result = sync(root, target)
    assert result.exit_code is ExitCode.INVALID
    assert "schema version" in result.invalid
