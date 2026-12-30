import os
import sys

import pytest

from courseops.execution.process import LaunchError, child_environment, run_process

PY = sys.executable


def test_captures_output_and_exit_code(tmp_path):
    code = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(4)"
    result = run_process([PY, "-c", code], cwd=tmp_path, timeout=30)
    assert (result.stdout, result.stderr, result.returncode) == ("out\n", "err\n", 4)
    assert not result.timed_out


def test_passes_stdin_and_normalizes_crlf(tmp_path):
    code = "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read().upper() + b'\\r\\n')"
    result = run_process([PY, "-c", code], cwd=tmp_path, timeout=30, stdin="ada")
    assert result.stdout == "ADA\n"


def test_unicode_output(tmp_path):
    result = run_process([PY, "-c", "print('café ✓')"], cwd=tmp_path, timeout=30)
    assert result.stdout == "café ✓\n"


def test_times_out_and_kills(tmp_path):
    result = run_process([PY, "-c", "while True: pass"], cwd=tmp_path, timeout=0.5)
    assert result.timed_out
    assert result.returncode is None


def test_output_is_bounded(tmp_path):
    code = "import sys; sys.stdout.write('x' * 5000)"
    result = run_process([PY, "-c", code], cwd=tmp_path, timeout=30, limit=100)
    assert result.truncated
    assert len(result.stdout) == 100


def test_missing_program(tmp_path):
    with pytest.raises(LaunchError):
        run_process(["definitely-not-a-program-xyz"], cwd=tmp_path, timeout=5)


def test_no_shell_interpolation(tmp_path):
    result = run_process(
        [PY, "-c", "import sys; print(sys.argv[1])", "$HOME; ls"], cwd=tmp_path, timeout=30
    )
    assert result.stdout == "$HOME; ls\n"


def test_environment_is_filtered(monkeypatch):
    monkeypatch.setenv("SECRET_TOKEN", "hunter2")
    env = child_environment({"EXTRA": "1"})
    assert "SECRET_TOKEN" not in env
    assert env["EXTRA"] == "1"
    assert env["PYTHONIOENCODING"] == "utf-8"
    assert ("PATH" in env) == ("PATH" in os.environ or "Path" in os.environ)
