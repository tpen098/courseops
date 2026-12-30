"""Exit codes, counts and stable ordering of command results."""

from courseops.models.diagnostics import Diagnostic, Severity
from courseops.models.result import ExitCode, Result


def item(rule, severity=Severity.ERROR, **fields):
    return Diagnostic(rule, severity, "m", **fields)


def test_exit_code_precedence():
    assert Result("check").exit_code is ExitCode.OK
    assert Result("check", [item("CR001", Severity.WARNING)]).exit_code is ExitCode.OK
    assert Result("check", [item("MD001")]).exit_code is ExitCode.FAILED
    assert Result("check", [item("MD001"), item("CF001")]).exit_code is ExitCode.INVALID
    assert Result("check", [item("CF001")], tooling="no python").exit_code is ExitCode.TOOLING
    assert Result("check", invalid="bad option").exit_code is ExitCode.INVALID


def test_suppressed_errors_do_not_fail_and_are_counted():
    result = Result("check", [item("MD001", suppressed="reason")])
    assert result.exit_code is ExitCode.OK
    assert result.counts() == {"error": 0, "warning": 0, "info": 0, "suppressed": 1}


def test_sort_by_module_order_then_path_line_and_rule():
    result = Result(
        "check",
        [
            item("MD001", module="b", path="modules/b/x.md", line=3),
            item("AS001", module="b", path="modules/b/x.md", line=3),
            item("CR001", module="a", path="modules/a/module.yaml"),
            item("ST001", path="course.yaml"),
        ],
        module_order={"b": 0, "a": 1},
    )
    result.sort()
    assert [d.rule for d in result.diagnostics] == ["ST001", "AS001", "MD001", "CR001"]
