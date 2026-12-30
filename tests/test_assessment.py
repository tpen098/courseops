"""Exercise assessment and pytest examples, through ``course test``."""

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from cli import COURSES, run_json


def statuses(payload: dict) -> dict[str, str]:
    found = {}
    for case in payload["data"]["cases"]:
        name = f"{case['module']}/{case['id']}"
        if case["candidate"]:
            name += f" [{case['candidate']}]"
        found[name] = case["status"]
    return found


def messages(payload: dict, rule: str) -> list[str]:
    return [d["message"] for d in payload["diagnostics"] if d["rule"] == rule]


def test_every_solution_is_assessed_and_starters_are_not():
    code, payload = run_json("test", "--root", str(COURSES / "python-only"))
    assert code == 0, payload["diagnostics"]
    found = statuses(payload)
    assert found["introduction/rectangle-area [solutions/rectangle_area.py]"] == "passed"
    assert found["introduction/rectangle-area [solutions/rectangle_area_v2.py]"] == "passed"
    assert not any("exercises/" in name for name in found)


def test_a_failing_alternative_fails_on_its_own():
    code, payload = run_json(
        "test", "--root", str(COURSES / "bad-examples"), "--exercise", "errors/double"
    )
    assert code == 1
    assert statuses(payload) == {
        "errors/double [solutions/double.py]": "passed",
        "errors/double [solutions/double_v2.py]": "failed",
    }
    [message] = messages(payload, "EX002")
    assert "double_v2.py" in message and "assert 9 == 8" in message


def test_starter_with_an_intended_syntax_error_still_assesses_its_solution():
    code, payload = run_json(
        "test", "--root", str(COURSES / "bad-examples"), "--exercise", "errors/fix-the-prints"
    )
    assert code == 0, payload["diagnostics"]
    assert statuses(payload)["errors/fix-the-prints [exercises/fix_the_prints.py]"] == "passed"


def test_starter_declared_broken_that_parses_is_py005(fixture_copy):
    root = fixture_copy("bad-examples")
    starter = root / "modules/errors/exercises/fix_the_prints.py"
    starter.write_text("print('one')\n", encoding="utf-8")
    code, payload = run_json("test", "--root", str(root), "--exercise", "errors/fix-the-prints")
    assert code == 1
    assert [d["rule"] for d in payload["diagnostics"]] == ["PY005"]


def test_zip_and_folder_solutions_satisfy_the_same_tests(fixture_copy):
    root = fixture_copy("python-only")
    module = root / "modules" / "introduction"
    with zipfile.ZipFile(module / "solution.zip", "w") as archive:
        for path in sorted((module / "solutions").rglob("*.py")):
            archive.write(path, path.relative_to(module / "solutions").as_posix())
    _, folder = run_json("test", "--root", str(COURSES / "python-only"))
    shutil.rmtree(module / "solutions")
    code, zipped = run_json("test", "--root", str(root))
    assert code == 0, zipped["diagnostics"]
    assert statuses(zipped) == statuses(folder)


def test_zipped_folder_solutions_satisfy_the_same_tests(fixture_copy):
    root = fixture_copy("advanced-patterns")
    module = root / "modules" / "patterns"
    with zipfile.ZipFile(module / "solution.zip", "w") as archive:
        for path in sorted((module / "solutions").rglob("*.py")):
            archive.write(path, path.relative_to(module / "solutions").as_posix())
    _, folder = run_json("test", "--root", str(COURSES / "advanced-patterns"))
    shutil.rmtree(module / "solutions")
    code, zipped = run_json("test", "--root", str(root))
    assert code == 0, zipped["diagnostics"]
    assert statuses(zipped) == statuses(folder)


def test_canonical_zip_with_a_nested_helper():
    code, payload = run_json("test", "--root", str(COURSES / "zip-solutions"))
    assert code == 0, payload["diagnostics"]
    assert set(statuses(payload).values()) == {"passed"}


def test_unusable_storage_is_reported_and_not_run():
    code, payload = run_json("test", "--root", str(COURSES / "solution-storage"))
    assert code == 1
    assert [d["rule"] for d in payload["diagnostics"]] == ["EX003", "EX003"]
    assert set(statuses(payload).values()) == {"skipped"}


def test_advanced_patterns_pass():
    code, payload = run_json("test", "--root", str(COURSES / "advanced-patterns"))
    assert code == 0, payload["diagnostics"]
    assert set(statuses(payload).values()) == {"passed"}


def edit(path: Path, old: str, new: str) -> None:
    path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")


def test_pytest_example_fails_with_another_failure_count(fixture_copy):
    root = fixture_copy("advanced-patterns")
    edit(root / "modules/patterns/module.yaml", "expect_failures: 1", "expect_failures: 2")
    code, payload = run_json("test", "--root", str(root), "--example", "patterns/failing-demo")
    assert code == 1
    [message] = messages(payload, "PY002")
    assert "1 of 2 tests failed, expected 2" in message


def test_pytest_example_with_a_collection_error_fails(fixture_copy):
    root = fixture_copy("advanced-patterns")
    (root / "modules/patterns/notes/parametrize/test_broken_import.py").write_text(
        "import not_a_module_xyz\n", encoding="utf-8"
    )
    code, payload = run_json("test", "--root", str(root), "--example", "patterns/parametrize-demo")
    assert code == 1
    [message] = messages(payload, "PY002")
    assert "could not collect" in message


def test_write_tests_solution_must_collect_tests(fixture_copy):
    root = fixture_copy("advanced-patterns")
    (root / "modules/patterns/solutions/test_validator.py").write_text(
        "def helper():\n    return 1\n", encoding="utf-8"
    )
    code, payload = run_json(
        "test", "--root", str(root), "--exercise", "patterns/test-the-validator"
    )
    assert code == 1
    assert messages(payload, "EX002") == [
        "exercise 'patterns/test-the-validator [solutions/test_validator.py]': "
        "no tests were collected"
    ]


def test_write_tests_solution_that_fails_against_its_target(fixture_copy):
    root = fixture_copy("advanced-patterns")
    edit(root / "modules/patterns/exercises/validator.py", "<= 130", "<= 120")
    code, payload = run_json(
        "test", "--root", str(root), "--exercise", "patterns/test-the-validator"
    )
    assert code == 1
    assert "tests failed" in messages(payload, "EX002")[0]


def test_missing_pytest_is_a_tooling_failure(fixture_copy, tmp_path):
    root = fixture_copy("advanced-patterns")
    venv = tmp_path / "bare"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True)
    python = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    with (root / "course.yaml").open("a", encoding="utf-8") as manifest:
        manifest.write(f"\npython:\n  command: ['{python}']\n")
    code, payload = run_json("test", "--root", str(root))
    assert code == 3
    assert "pytest is not installed" in payload["error"]
