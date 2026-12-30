import sys

import pytest

from courseops.adapters.python.examples import check_intended_syntax_error, run_example
from courseops.adapters.python.interpreter import select_interpreter
from courseops.config.manifest import Example


@pytest.fixture(scope="module")
def python(tmp_path_factory):
    return select_interpreter([sys.executable], None, tmp_path_factory.mktemp("probe"))


def run(python, tmp_path, source, **fields):
    case = tmp_path / str(len(list(tmp_path.iterdir())))
    module = case / "module"
    (module / "notes").mkdir(parents=True)
    (module / "notes" / "case.py").write_text(source, encoding="utf-8")
    for name, text in fields.pop("files", {}).items():
        (module / name).parent.mkdir(parents=True, exist_ok=True)
        (module / name).write_text(text, encoding="utf-8")
    example = Example.model_validate({"id": "case", "file": "notes/case.py", **fields})
    workspace = case / "workspace"
    workspace.mkdir()
    return [(p.rule, p.message) for p in run_example(python, module, example, workspace)]


def test_passing_example_with_stdin_and_args(python, tmp_path):
    source = "import sys\nprint(input(), sys.argv[1:])\n"
    assert run(python, tmp_path, source, stdin="ada\n", args=["-x"], stdout="ada ['-x']\n") == []


def test_expected_exception_by_name_or_base(python, tmp_path):
    assert run(python, tmp_path, "{}['k']\n", raises="KeyError") == []
    assert run(python, tmp_path, "{}['k']\n", raises="LookupError") == []
    assert run(python, tmp_path, "{}['k']\n", raises="builtins.KeyError") == []


def test_wrong_exception(python, tmp_path):
    problems = run(python, tmp_path, "{}['k']\n", raises="ValueError")
    assert problems == [("PY002", "raised KeyError, expected ValueError")]


def test_missing_exception(python, tmp_path):
    problems = run(python, tmp_path, "print(1)\n", raises="ValueError")
    assert problems == [("PY002", "did not raise ValueError; exit code 0")]


def test_unexpected_exception(python, tmp_path):
    problems = run(python, tmp_path, "raise RuntimeError('boom')\n")
    assert problems == [("PY002", "raised RuntimeError 'boom', expected no error")]


def test_declared_exit_code_and_stderr(python, tmp_path):
    source = "import sys\nprint('bad', file=sys.stderr)\nsys.exit(2)\n"
    assert run(python, tmp_path, source, exit_code=2, stderr="bad\n") == []
    problems = run(python, tmp_path, source)
    assert problems == [("PY002", "exited with code 2, expected 0")]


def test_string_exit_is_code_one(python, tmp_path):
    assert run(python, tmp_path, "raise SystemExit('stop')\n", exit_code=1, stderr="stop\n") == []


def test_interpreter_crash_without_a_result(python, tmp_path):
    problems = run(python, tmp_path, "import os\nos._exit(7)\n")
    assert problems[0][0] == "PY002"
    assert "without a Python result" in problems[0][1]


def test_timeout(python, tmp_path):
    problems = run(python, tmp_path, "while True: pass\n", timeout=0.5)
    assert problems == [("PY004", "did not finish within 0.5 seconds")]


def test_syntax_error_is_not_an_output_mismatch(python, tmp_path):
    problems = run(python, tmp_path, "if True\n    pass\n", stdout="x")
    assert [rule for rule, _ in problems] == ["PY001"]


def test_imports_a_sibling_and_reads_a_fixture(python, tmp_path):
    source = "import helper\nprint(helper.X, open('data/in.txt').read())\n"
    files = {"notes/helper.py": "X = 1\n", "data/in.txt": "hi"}
    assert (
        run(python, tmp_path, source, files=files, fixtures=["data/in.txt"], stdout="1 hi\n") == []
    )


def test_crlf_in_expected_output(python, tmp_path):
    assert run(python, tmp_path, "print('a')\n", stdout="a\r\n") == []


def test_intended_syntax_error_that_parses(python, tmp_path):
    good = tmp_path / "good.py"
    good.write_text("print(1)\n")
    bad = tmp_path / "bad.py"
    bad.write_text("print(1\n")
    assert [p.rule for p in check_intended_syntax_error(python, good, tmp_path)] == ["PY005"]
    assert check_intended_syntax_error(python, bad, tmp_path) == []
