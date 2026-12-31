"""``course migrate --dry-run`` reads an existing course and changes nothing."""

import shutil
import zipfile
from pathlib import Path

import pytest
from cli import COURSES, run, run_json

LEGACY = Path(__file__).parent / "fixtures" / "legacy" / "day-course"


@pytest.fixture
def legacy(tmp_path):
    root = tmp_path / "day-course"
    shutil.copytree(LEGACY, root)
    with zipfile.ZipFile(root / "day_01" / "solution.zip", "w") as archive:
        archive.writestr("solution/double.py", "def double(n):\n    return n * 2\n")
        archive.writestr("solution/double_v2.py", "def double(n):\n    return n + n\n")
    return root


def tree(folder):
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def test_reports_every_kind_of_change_and_writes_nothing(legacy):
    before = tree(legacy)
    code, payload = run_json("migrate", "--dry-run", "--root", str(legacy))
    assert code == 0
    data = payload["data"]
    assert tree(legacy) == before
    renames = {(r["from"], r["to"]) for r in data["renames"]}
    assert ("day_02", "modules/02-loops") in renames
    assert ("day_01", "modules/01-<topic>") in renames
    assert ("day_01/exercise", "modules/01-<topic>/exercises") in renames
    assert data["manifests"][0]["path"] == "course.yaml"
    assert data["manifests"][0]["modules"] == ["01-<topic>", "02-loops"]
    assert [r["path"] for r in data["repacks"]] == ["day_01/solution.zip"]
    declared = {t["path"]: t["to"] for t in data["translations"]}
    assert declared["day_01/exercise/fix_prints.py"] == "exercise with 'syntax_error: true'"
    assert declared["day_02/notes/13_parametrize"] == "a 'pytest' example"
    assert declared["day_02/exercise/library_app"] == "a folder exercise"
    assert declared["day_02/notes/05_error.py"] == "an example with 'raises: ValueError'"
    assert (
        "alternative solution of double.py" in declared["modules/01-<topic>/solutions/double_v2.py"]
    )
    manual = {m["path"]: m["what"] for m in data["manual"]}
    assert "same_as" in manual["day_02/solution/count_v2.py"]
    assert "raises" in manual["day_01/notes/02_input_is_text.py"]
    assert "day_02/requirements.txt" not in manual
    assert declared["day_02/requirements.txt"] == "the module's own requirements.txt"
    assert [d["path"] for d in data["deletions"]] == ["day_02/day_02_loops.pdf"]


def test_refuses_to_run_without_dry_run(legacy):
    before = tree(legacy)
    result = run("migrate", "--root", str(legacy))
    assert result.returncode == 2
    assert "--dry-run" in result.stdout
    assert tree(legacy) == before


def test_a_course_that_already_meets_the_contract_needs_no_renames():
    code, payload = run_json("migrate", "--dry-run", "--root", str(COURSES / "python-only"))
    assert code == 0
    assert payload["data"]["renames"] == []
    assert "course.yaml" not in [m["path"] for m in payload["data"]["manifests"]]


def test_finds_modules_inside_a_grouping_folder(tmp_path):
    for folder in ("day_01", "bonus/01_python_plus", "bonus/02_data"):
        (tmp_path / folder / "notes").mkdir(parents=True)
        (tmp_path / folder / "notes" / "01_hello.py").write_text("print('hi')\n")
    (tmp_path / "README.md").write_text("# Course\n")
    code, payload = run_json("migrate", "--dry-run", "--root", str(tmp_path))
    assert code == 0
    data = payload["data"]
    assert data["modules"] == 3
    renames = {(r["from"], r["to"]) for r in data["renames"]}
    assert ("bonus/01_python_plus", "modules/bonus-python-plus") in renames
    assert ("bonus/02_data", "modules/bonus-data") in renames
    why = {r["from"]: r["why"] for r in data["renames"]}
    assert "out of bonus/" in why["bonus/02_data"]
    assert data["manifests"][0]["modules"] == ["01-<topic>", "bonus-python-plus", "bonus-data"]


def test_finds_decks_one_folder_down_and_skips_documentation(tmp_path):
    slides = tmp_path / "slides"
    (slides / "theme" / "day-01").mkdir(parents=True)
    (slides / "components").mkdir()
    (slides / "README.md").write_text("# Slides\n")
    (slides / "AGENTS.md").write_text("# Notes\n")
    (slides / "theme" / "day-01.md").write_text("---\ntheme: default\n---\n# Day 1\n")
    (slides / "theme" / "notes.md").write_text("Some notes\n")
    (slides / "theme" / "day-01" / "part.md").write_text("---\n---\n")
    (slides / "components" / "Card.md").write_text("---\n---\n")
    (tmp_path / "README.md").write_text("# Course\n")
    code, payload = run_json("migrate", "--dry-run", "--root", str(tmp_path))
    assert code == 0
    declared = {t["path"]: t["to"] for t in payload["data"]["translations"]}
    assert declared["slides/"] == "presentations.decks: theme/day-01.md"
