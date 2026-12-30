"""``course test`` end to end, through the installed command."""

import shutil
import sys
from pathlib import Path

from cli import COURSES, run, run_json


def cases(payload: dict) -> dict[str, str]:
    return {
        f"{c['module']}/{c['id']}" + (f" [{c['candidate']}]" if c["candidate"] else ""): c["status"]
        for c in payload["data"]["cases"]
    }


def rules(payload: dict) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for item in payload["diagnostics"]:
        found.setdefault(item["item"], []).append(item["rule"])
    return found


def test_valid_course_passes():
    code, payload = run_json("test", "--root", str(COURSES / "python-only"))
    assert code == 0, payload["diagnostics"]
    assert payload["command"] == "test"
    assert cases(payload)["introduction/greeting"] == "passed"
    assert cases(payload)["introduction/fragment"] == "skipped"


def test_bad_examples_are_told_apart():
    code, payload = run_json("test", "--root", str(COURSES / "bad-examples"))
    assert code == 1
    found = rules(payload)
    assert found["wrong-exception"] == ["PY002"]
    assert found["wrong-output"] == ["PY002"]
    assert found["unexpected-exit"] == ["PY002"]
    assert found["endless"] == ["PY004"]
    assert found["undeclared-syntax"] == ["PY001"]
    assert "intended-syntax" not in found
    assert "intended-indentation" not in found
    assert found["double"] == ["EX002"]
    assert found["sum-loop"] == ["PY003"]


def test_select_one_example():
    code, payload = run_json(
        "test", "--root", str(COURSES / "bad-examples"), "--example", "errors/wrong-output"
    )
    assert code == 1
    assert list(cases(payload)) == ["errors/wrong-output"]
    assert payload["scope"]["modules"] == ["errors"]


def test_unknown_selection_is_invalid():
    result = run("test", "--root", str(COURSES / "python-only"), "--example", "nope/missing")
    assert result.returncode == 2
    assert "unknown example nope/missing" in result.stdout + result.stderr


def test_jobs_keep_the_reported_order():
    root = str(COURSES / "bad-examples")
    _, serial = run_json("test", "--root", root)
    _, parallel = run_json("test", "--root", root, "--jobs", "4")
    assert serial["data"]["cases"] == parallel["data"]["cases"]
    assert serial["diagnostics"] == parallel["diagnostics"]


def test_keep_workspace_keeps_failed_cases_only():
    code, payload = run_json(
        "test",
        "--root",
        str(COURSES / "bad-examples"),
        "--example",
        "errors/wrong-output",
        "--example",
        "errors/intended-syntax",
        "--keep-workspace",
    )
    assert code == 1
    kept = {c["id"]: c["workspace"] for c in payload["data"]["cases"]}
    assert kept["intended-syntax"] is None
    workspace = Path(kept["wrong-output"])
    assert (workspace / "notes" / "wrong_output.py").is_file()
    assert "workspace kept at" in payload["diagnostics"][0]["suggestion"]
    shutil.rmtree(workspace.parent)


def set_python(root: Path, block: str) -> None:
    manifest = root / "course.yaml"
    text = manifest.read_text(encoding="utf-8").replace('python:\n  requires: ">=3.12"\n', "")
    manifest.write_text(text + block, encoding="utf-8")


def test_unavailable_python_is_a_tooling_failure(fixture_copy):
    root = fixture_copy("python-only")
    set_python(root, 'python:\n  command: ["no-such-python-xyz"]\n')
    code, payload = run_json("test", "--root", str(root))
    assert code == 3
    assert "not available" in payload["error"]


def test_wrong_python_version_is_a_tooling_failure(fixture_copy):
    root = fixture_copy("python-only")
    set_python(root, 'python:\n  requires: ">=99"\n')
    code, payload = run_json("test", "--root", str(root))
    assert code == 3
    assert "requires >=99" in payload["error"]


def test_unreadable_requires_is_invalid(fixture_copy):
    root = fixture_copy("python-only")
    set_python(root, 'python:\n  requires: "soon"\n')
    code, _ = run_json("test", "--root", str(root))
    assert code == 2


def test_configured_command_prefix_is_used(fixture_copy):
    root = fixture_copy("python-only")
    set_python(root, f"python:\n  command: ['{sys.executable}']\n")
    code, payload = run_json("test", "--root", str(root))
    assert code == 0, payload
    assert payload["data"]["python"]["command"] == [sys.executable]


def test_human_report_lists_cases():
    result = run("test", "--root", str(COURSES / "python-only"))
    assert result.returncode == 0
    assert "passed   example  introduction/greeting" in result.stdout
    assert "test python-only: passed" in result.stdout
