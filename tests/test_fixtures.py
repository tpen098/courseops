"""Keep the fixture courses honest: indexed, complete and matching their generator."""

import importlib.util
import re
import zipfile
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
COURSES = FIXTURES / "courses"
COURSE_DIRS = sorted(p for p in COURSES.iterdir() if p.is_dir())
VALID = ["python-only", "with-slides", "zip-solutions", "advanced-patterns", "student-export"]


def load_generator():
    spec = importlib.util.spec_from_file_location("build_archives", FIXTURES / "build_archives.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_course_is_indexed_and_every_index_row_exists():
    index = (FIXTURES / "README.md").read_text(encoding="utf-8")
    listed = set(re.findall(r"^\| `([a-z0-9-]+)` \|", index, flags=re.MULTILINE))
    assert listed == {p.name for p in COURSE_DIRS}


@pytest.mark.parametrize("course", COURSE_DIRS, ids=lambda p: p.name)
def test_course_has_root_files(course):
    assert (course / "README.md").is_file()
    assert (course / "course.yaml").is_file()


@pytest.mark.parametrize("course", COURSE_DIRS, ids=lambda p: p.name)
def test_fixture_tree_has_no_symlinks(course):
    assert not [p for p in course.rglob("*") if p.is_symlink()]


@pytest.mark.parametrize("name", VALID)
def test_valid_courses_parse_as_python(name):
    for path in (COURSES / name).rglob("*.py"):
        compile(path.read_text(encoding="utf-8"), str(path), "exec")


def test_committed_archives_match_generator():
    generator = load_generator()
    committed = {str(p.relative_to(COURSES)) for p in COURSES.rglob("*.zip")}
    assert committed == {str(Path(name)) for name in generator.ARCHIVES}

    for relative, entries in generator.ARCHIVES.items():
        with zipfile.ZipFile(COURSES / relative) as archive:
            infos = archive.infolist()
            actual = [(i.filename, archive.read(i), i.external_attr >> 16) for i in infos]
        expected = [
            (
                name,
                data,
                (generator.SYMLINK_MODE if kind == "symlink" else generator.FILE_MODE) >> 16,
            )
            for name, data, kind in entries
        ]
        assert actual == expected, relative
