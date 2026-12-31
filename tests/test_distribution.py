"""The student export: allowlist selection, generated files, archives and manifests."""

import hashlib
import io
import json
import os
import zipfile

import pytest
from cli import COURSES, run_json

from courseops.distribution.runner import ExportOptions, run_export
from courseops.models.result import ExitCode


def export(root, kind="all", dry_run=False):
    return run_export(ExportOptions(root=root, kind=kind, dry_run=dry_run))


def archive_files(root):
    [archive] = (root / "dist/archives").iterdir()
    with zipfile.ZipFile(archive) as opened:
        top = root.name + "/"
        return {n.removeprefix(top): opened.read(n) for n in opened.namelist()}


def set_distribution(root, text):
    manifest = root / "course.yaml"
    manifest.write_text(manifest.read_text(encoding="utf-8") + text, encoding="utf-8")


def test_python_only_course_skips_slides_and_ships_only_student_files(fixture_copy):
    root = fixture_copy("python-only")
    result = export(root)
    assert result.exit_code is ExitCode.OK, result.diagnostics
    assert "no presentations" in result.data["skipped"]
    files = archive_files(root)
    assert sorted(files) == [
        "CONTENTS.md",
        "README.md",
        "modules/functions/notes/define_call.py",
        "modules/introduction/assets/flow.svg",
        "modules/introduction/exercises/rectangle_area.py",
        "modules/introduction/notes/division_error.py",
        "modules/introduction/notes/fragment.py",
        "modules/introduction/notes/greeting.py",
        "modules/introduction/notes/introduction.md",
    ]
    assert (root / "dist/archives/python-only-0.1.0-student.zip").is_file()
    index = files["CONTENTS.md"].decode()
    assert "## 1. Introduction" in index and "## 2. Functions" in index


def test_private_material_never_ships_and_risky_files_are_flagged(fixture_copy):
    root = fixture_copy("student-export")
    (root / ".git").mkdir()
    (root / ".git/config").write_text("[core]\n", encoding="utf-8")
    (root / "dist").mkdir()
    (root / "dist/old-student.zip").write_bytes(b"old")
    result = export(root)
    assert result.exit_code is ExitCode.OK, result.diagnostics
    files = archive_files(root)
    assert "modules/basics/tests/test_double.py" in files  # public and enabled
    assert "modules/basics/tests/test_triple.py" not in files  # private
    assert "pyproject.toml" in files
    assert files["modules/basics/requirements.txt"].startswith(b"# The basics module")
    for private in ["course.yaml", "instructor-notes.txt", "modules/basics/module.yaml"]:
        assert private not in files
    assert not [p for p in files if "solutions/" in p or p.startswith((".git", "dist"))]
    assert not [p for p in files if p.endswith((".env", ".key"))]
    flagged = {d.path for d in result.diagnostics if d.rule == "DS002"}
    assert flagged == {"modules/basics/notes/.env", "modules/basics/assets/server.key"}
    assert (root / "dist/old-student.zip").read_bytes() == b"old"


def test_solution_archive_holds_the_declared_solutions_and_their_data(fixture_copy):
    root = fixture_copy("student-export")
    (root / "modules/basics/solutions/draft.py").write_text("x = 1\n", encoding="utf-8")
    (root / "modules/basics/solutions/server.key").write_text("secret\n", encoding="utf-8")
    assert export(root).exit_code is ExitCode.OK
    data = archive_files(root)["modules/basics/solution.zip"]
    with zipfile.ZipFile(io.BytesIO(data)) as inner:
        assert inner.namelist() == ["data/numbers.csv", "double.py", "triple.py"]
        source = root / "modules/basics/solutions/double.py"
        assert inner.read("double.py") == source.read_bytes()
    assert result_notices(root) == ["solutions will be shipped: distribution.solutions is 'zip'"]


def result_notices(root):
    return export(root, dry_run=True).data["notices"]


def test_solutions_stored_as_a_zip_ship_the_same_way(fixture_copy):
    root = fixture_copy("zip-solutions")
    set_distribution(root, "\ndistribution:\n  solutions: zip\n")
    assert export(root).exit_code is ExitCode.OK
    files = archive_files(root)
    [archive] = [p for p in files if p.endswith("solution.zip")]
    assert not [
        p for p in files if p.endswith(".py") and "/exercises/" not in p and "/notes/" not in p
    ]
    assert zipfile.ZipFile(io.BytesIO(files[archive])).namelist()


def test_no_solutions_and_no_tests_ship_by_default(fixture_copy):
    root = fixture_copy("student-export")
    text = (root / "course.yaml").read_text(encoding="utf-8")
    text = text.replace("  include_public_tests: true\n", "").replace("  solutions: zip\n", "")
    (root / "course.yaml").write_text(text, encoding="utf-8")
    assert export(root).exit_code is ExitCode.OK
    files = archive_files(root)
    assert not [p for p in files if "/tests/" in p or p.endswith("solution.zip")]


def test_repeated_exports_are_byte_identical_and_hashes_match(fixture_copy):
    root = fixture_copy("student-export")
    export(root)
    first = next((root / "dist/archives").iterdir()).read_bytes()
    export(root)
    assert next((root / "dist/archives").iterdir()).read_bytes() == first
    report = json.loads((root / "dist/reports/export-manifest.json").read_text(encoding="utf-8"))
    files = archive_files(root)
    assert [f["path"] for f in report["files"]] == sorted(files)
    for record in report["files"]:
        assert record["sha256"] == hashlib.sha256(files[record["path"]]).hexdigest()
    assert report["solutions_shipped"] is True
    assert report["archive"] == "dist/archives/student-export-2.0-student.zip"


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need extra rights on Windows")
def test_symbolic_links_are_never_followed(fixture_copy, tmp_path):
    root = fixture_copy("student-export")
    secret = tmp_path / "secret.txt"
    secret.write_text("secret", encoding="utf-8")
    (root / "modules/loops/notes/link.txt").symlink_to(secret)
    result = export(root)
    assert "modules/loops/notes/link.txt" not in archive_files(root)
    assert "modules/loops/notes/link.txt" in {d.path for d in result.diagnostics}


@pytest.mark.parametrize("item", ["course.yaml", "modules/basics", "dist", "../outside", "nope"])
def test_include_root_refuses_private_escaping_or_missing_paths(fixture_copy, item):
    root = fixture_copy("python-only")
    (root / "dist").mkdir()
    set_distribution(root, f"\ndistribution:\n  include_root:\n    - {item}\n")
    result = export(root)
    assert result.exit_code in (ExitCode.FAILED, ExitCode.INVALID)
    assert not (root / "dist/archives").exists()


def test_dry_run_lists_files_and_writes_nothing(fixture_copy):
    root = fixture_copy("student-export")
    result = export(root, dry_run=True)
    assert result.exit_code is ExitCode.OK
    paths = [f["path"] for f in result.data["files"]]
    assert "modules/basics/solution.zip" in paths
    assert not (root / "dist").exists()


def test_static_problems_stop_the_export(fixture_copy):
    root = fixture_copy("invalid-references")
    result = export(root)
    assert result.exit_code is ExitCode.FAILED
    assert not (root / "dist").exists()


def test_slide_pdfs_ship_only_when_exported_and_requested(fixture_copy, fake_slidev):
    root = fixture_copy("with-slides")
    fake_slidev(root / "slides")
    result = export(root)
    assert result.exit_code is ExitCode.OK, result.diagnostics
    files = archive_files(root)
    assert files["slides/basics.pdf"].startswith(b"%PDF-")
    assert not [p for p in files if p.startswith("slides/") and p != "slides/basics.pdf"]
    set_distribution(root, "\ndistribution:\n  include_pdfs: false\n")
    export(root, kind="student")
    assert "slides/basics.pdf" not in archive_files(root)


def test_slides_kind_exports_pdfs_without_an_archive(fixture_copy, fake_slidev):
    root = fixture_copy("with-slides")
    fake_slidev(root / "slides")
    result = export(root, kind="slides")
    assert result.data["decks"][0]["status"] == "built"
    assert (root / "dist/presentations/basics.pdf").is_file()
    assert not (root / "dist/archives").exists()


def test_missing_slidev_stops_an_archive_that_needs_pdfs(fixture_copy):
    root = fixture_copy("with-slides")
    result = export(root)
    assert result.exit_code is ExitCode.TOOLING
    assert not (root / "dist/archives").exists()


def test_cli_dry_run_json_states_that_solutions_ship():
    code, payload = run_json("export", "--dry-run", "--root", str(COURSES / "student-export"))
    assert code == 0
    assert payload["data"]["notices"] == [
        "solutions will be shipped: distribution.solutions is 'zip'"
    ]
    assert not (COURSES / "student-export/dist").exists()
