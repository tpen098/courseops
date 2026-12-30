"""Root finding, module folder prefixes and the course inventory."""

from pathlib import Path

import pytest

from courseops.config.loader import ConfigError
from courseops.discovery.inventory import RootNotFoundError, find_root, load_course, split_prefix

COURSES = Path(__file__).parent / "fixtures" / "courses"


def test_find_root_walks_up(tmp_path):
    root = COURSES / "python-only"
    assert find_root(root / "modules" / "introduction" / "notes") == root.resolve()
    with pytest.raises(RootNotFoundError):
        find_root(tmp_path)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("introduction", (None, "introduction")),
        ("01-introduction", (1, "introduction")),
        ("02_loops", (2, "loops")),
        ("2d-graphics", (None, "2d-graphics")),
    ],
)
def test_split_prefix(name, expected):
    assert split_prefix(name) == expected


def test_valid_course_inventory():
    course = load_course(COURSES / "python-only")
    assert [m.id for m in course.modules] == ["introduction", "functions"]
    assert course.modules[0].manifest.exercises[0].id == "rectangle-area"
    assert not course.missing and not course.ambiguous and not course.undeclared


def test_numbered_modules_use_ids_without_prefix():
    course = load_course(COURSES / "numbered-modules")
    assert [(m.id, m.directory.prefix) for m in course.modules] == [
        ("introduction", 1),
        ("loops", 2),
        ("functions", 4),
        ("review", 3),
    ]


def test_missing_undeclared_and_duplicate_modules():
    missing = load_course(COURSES / "missing-module")
    assert missing.missing == ("absent",)
    assert [d.name for d in missing.undeclared] == ["stray"]
    duplicates = load_course(COURSES / "duplicate-module-ids")
    assert [d.name for d in duplicates.ambiguous["basics"]] == ["01-basics", "basics"]
    assert [m.id for m in duplicates.modules] == ["loops"]


def test_invalid_module_keeps_issues_and_invalid_root_raises():
    course = load_course(COURSES / "invalid-config" / "modules" / ".." / ".." / "python-only")
    assert course.modules
    with pytest.raises(ConfigError):
        load_course(COURSES / "invalid-config")


def test_module_without_manifest(fixture_copy):
    root = fixture_copy("python-only")
    (root / "modules" / "functions" / "module.yaml").unlink()
    module = load_course(root).module("functions")
    assert module.manifest is None and not module.has_manifest
