"""``course check`` and ``course explain`` as subprocesses: exit codes and JSON."""

import subprocess

from cli import COURSES, run, run_json


def test_valid_course_passes_with_parseable_json():
    code, payload = run_json("check", "--root", str(COURSES / "python-only"))
    assert code == 0
    assert payload["schema_version"] == 1
    assert payload["command"] == "check"
    assert payload["status"] == "passed"
    assert payload["course"] == "python-only"
    assert payload["scope"]["modules"] == ["introduction", "functions"]


def test_root_is_found_from_a_subfolder():
    result = run("check", cwd=COURSES / "python-only" / "modules" / "introduction")
    assert result.returncode == 0, result.stdout
    assert "passed" in result.stdout


def test_invalid_manifest_exits_2_with_cf001():
    code, payload = run_json("check", "--root", str(COURSES / "invalid-config"))
    assert code == 2
    assert [d["rule"] for d in payload["diagnostics"]] == ["CF001"]
    assert payload["diagnostics"][0]["line"] == 6


def test_missing_root_and_unknown_module_exit_2(tmp_path):
    code, payload = run_json("check", "--root", str(tmp_path))
    assert code == 2 and "course.yaml" in payload["error"]
    code, payload = run_json("check", "--root", str(COURSES / "python-only"), "--module", "nope")
    assert code == 2 and "nope" in payload["error"]


def test_human_output_has_no_traceback():
    result = run("check", "--root", str(COURSES / "invalid-config"))
    assert result.returncode == 2
    assert "CF001" in result.stdout and "Traceback" not in result.stderr


def test_explain_known_and_unknown_rules():
    result = run("explain", "py005")
    assert result.returncode == 0
    assert "PY005" in result.stdout and "syntax_error: true" in result.stdout
    assert run("explain", "ZZ999").returncode == 2


def test_changed_takes_an_optional_ref(fixture_copy):
    root = fixture_copy("python-only")
    for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "start"]):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=root,
            check=True,
            capture_output=True,
        )
    for args in (["--changed", "--root", str(root)], ["--root", str(root), "--changed"]):
        code, payload = run_json("check", *args)
        assert code == 0, payload
        assert payload["scope"]["modules"] == []
    code, payload = run_json("check", "--root", str(root), "--changed", "no-such-ref")
    assert code == 2 and "no-such-ref" in payload["error"]
