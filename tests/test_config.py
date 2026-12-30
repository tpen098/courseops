"""Manifest loading: safe YAML, duplicate keys, strict models and readable issues."""

from pathlib import Path

import pytest

from courseops.config.loader import ConfigError
from courseops.config.validate import load_course_manifest, load_module_manifest

COURSES = Path(__file__).parent / "fixtures" / "courses"

MINIMAL = "version: 1\ncourse:\n  id: demo\n  name: Demo\n  language: python\nmodules:\n  - intro\n"


def write(tmp_path, text, name="course.yaml"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def issues(loader, path, *args):
    with pytest.raises(ConfigError) as caught:
        loader(path, *args)
    return caught.value.issues


def test_minimal_course_manifest_loads_with_defaults(tmp_path):
    manifest = load_course_manifest(write(tmp_path, MINIMAL))
    assert manifest.modules == ["intro"]
    assert manifest.python.command == ["python"]
    assert manifest.presentations is None
    assert manifest.distribution.solutions == "none"


def test_duplicate_key_is_reported_with_both_lines():
    found = issues(load_course_manifest, COURSES / "invalid-config" / "course.yaml")
    assert len(found) == 1
    assert "duplicate key 'name'" in found[0].message
    assert "line 5" in found[0].message
    assert found[0].line == 6


def test_module_schema_errors_are_all_reported():
    path = COURSES / "invalid-config" / "modules" / "intro" / "module.yaml"
    found = issues(load_module_manifest, path, "modules/intro/module.yaml")
    by_location = {issue.location: issue for issue in found}
    assert by_location["duration"].line == 2
    assert by_location["summary"].message == "unknown key"
    assert "at least one solution" in by_location["exercises[0]"].message


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (MINIMAL.replace("version: 1", "version: 2"), "unsupported schema version 2"),
        (MINIMAL.replace("id: demo", "id: Demo Course"), "not a valid ID"),
        (MINIMAL.replace("language: python", "language: ruby"), "Input should be 'python'"),
        (MINIMAL + "  - intro\n", "module IDs must be unique"),
        (MINIMAL.replace("  - intro\n", ""), "valid list"),
        (MINIMAL + "release: 1.0\n", "unknown key"),
        ("- just\n- a list\n", "top level must be a mapping"),
        ("", "file is empty"),
        ("version: [1\n", "invalid YAML"),
    ],
)
def test_course_manifest_rejections(tmp_path, text, expected):
    found = issues(load_course_manifest, write(tmp_path, text))
    assert any(expected in issue.message for issue in found), found


def test_wrong_types_are_not_coerced(tmp_path):
    text = MINIMAL.replace("  language: python\n", "  language: python\n  release: 1.5\n")
    found = issues(load_course_manifest, write(tmp_path, text))
    assert found[0].location == "course.release"


MODULE = "title: T\nduration: 30\n"


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("examples:\n  - id: a\n    file: a.py\n    raises: SyntaxError\n", "syntax_error: true"),
        (
            "examples:\n  - id: a\n    file: a.py\n    pytest: t/\n",
            "exactly one of 'file' or 'pytest'",
        ),
        ("examples:\n  - id: a\n    pytest: t/\n    stdout: x\n", "does not take: stdout"),
        ("examples:\n  - id: a\n    file: a.py\n    expect_failures: 1\n", "only to 'pytest'"),
        (
            "examples:\n  - id: a\n    file: a.py\n    syntax_error: true\n    stdout: x\n",
            "never run",
        ),
        ("examples:\n  - id: a\n    file: a.py\n    execute: false\n    stdout: x\n", "not run"),
        ("examples:\n  - id: a\n    file: ../a.py\n", "must not contain '..'"),
        ("examples:\n  - id: a\n    file: /tmp/a.py\n", "must be relative"),
        ("examples:\n  - id: a\n    file: a.py\n  - id: a\n    file: b.py\n", "example IDs"),
        (
            "exercises:\n  - id: e\n    mode: write-tests\n    starter: s.py\n"
            "    solutions: [x.py]\n",
            "needs a 'target'",
        ),
        (
            "exercises:\n  - id: e\n    starter: s.py\n    solutions: [x.py]\n    tests: [t.py]\n"
            "    ast:\n      - require: Loop\n        message: m\n",
            "not a Python AST node type",
        ),
        ("prerequisites: [a, a]\n", "prerequisites must be unique"),
    ],
)
def test_module_manifest_rejections(tmp_path, body, expected):
    path = write(tmp_path, MODULE + body, "module.yaml")
    found = issues(load_module_manifest, path, "module.yaml")
    assert any(expected in issue.message for issue in found), found


def test_duration_must_be_positive(tmp_path):
    path = write(tmp_path, "title: T\nduration: 0\n", "module.yaml")
    assert issues(load_module_manifest, path, "module.yaml")[0].location == "duration"


@pytest.mark.parametrize(
    "course", ["python-only", "with-slides", "zip-solutions", "advanced-patterns", "bad-examples"]
)
def test_fixture_manifests_are_schema_valid(course):
    root = COURSES / course
    manifest = load_course_manifest(root / "course.yaml")
    for module_dir in (root / "modules").iterdir():
        load_module_manifest(module_dir / "module.yaml", "module.yaml")
    assert manifest.course.id == course
