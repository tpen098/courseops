"""End-to-end behavior of the installed commands, from init to publish --dry-run."""

from cli import COURSES, run, run_json


def test_fresh_scaffold_passes_check_and_info_reports_it(tmp_path):
    root = tmp_path / "my-course"
    assert run("init", str(root)).returncode == 0
    code, payload = run_json("check", "--root", str(root))
    assert code == 0 and payload["diagnostics"] == []
    assert run("add", "loops", "--duration", "90", cwd=root).returncode == 0
    code, payload = run_json("info", cwd=root)
    assert code == 0
    assert [m["id"] for m in payload["data"]["modules"]] == ["introduction", "loops"]
    assert payload["data"]["total_minutes"] == 150
    code, payload = run_json("test", cwd=root)
    assert code == 0, payload["diagnostics"]
    workflow = (root / ".github" / "workflows" / "checks.yml").read_text(encoding="utf-8")
    assert "course check" in workflow and "course test" in workflow


def test_init_refuses_to_overwrite(tmp_path):
    (tmp_path / "taken").mkdir()
    (tmp_path / "taken" / "file.txt").write_text("keep")
    result = run("init", str(tmp_path / "taken"))
    assert result.returncode == 2 and "not an empty folder" in result.stderr
    assert (tmp_path / "taken" / "file.txt").read_text() == "keep"


def test_info_reports_order_durations_counts_and_decks():
    code, payload = run_json("info", "--root", str(COURSES / "python-only"))
    assert code == 0
    data = payload["data"]
    assert data["course"]["release"] == "0.1.0"
    assert [(m["id"], m["duration"]) for m in data["modules"]] == [
        ("introduction", 60),
        ("functions", 90),
    ]
    assert data["modules"][0]["solutions"] == 2
    assert data["presentations"] is None
    code, payload = run_json("info", "--root", str(COURSES / "with-slides"))
    assert payload["data"]["presentations"]["decks"][0]["modules"] == ["basics"]


def test_info_on_invalid_manifests_exits_2():
    code, payload = run_json("info", "--root", str(COURSES / "invalid-config"))
    assert code == 2 and payload["diagnostics"][0]["rule"] == "CF001"


def test_broken_courses_give_stable_actionable_diagnostics():
    code, payload = run_json("check", "--root", str(COURSES / "invalid-references"))
    assert code == 1
    found = [
        (d["rule"], d["path"], d["line"]) for d in payload["diagnostics"] if not d["suppressed"]
    ]
    assert found == [
        ("CF002", "course.yaml", 15),
        ("CR002", "modules/basics/module.yaml", 5),
        ("CR002", "modules/loops/module.yaml", 6),
        ("EX001", "modules/loops/module.yaml", 16),
        ("MD001", "modules/loops/notes/loops.md", 3),
        ("AS001", "modules/loops/notes/loops.md", 5),
    ]
    assert payload["suppressions"][0]["matched"] == 1


def test_json_output_is_one_clean_document():
    for args in (["check"], ["info"]):
        result = run(*args, "--root", str(COURSES / "missing-module"), "--format", "json")
        assert result.stderr == ""
        assert result.stdout.lstrip().startswith("{") and result.stdout.rstrip().endswith("}")


def test_human_output_has_no_color_codes_when_piped():
    result = run("check", "--root", str(COURSES / "numbered-modules"))
    assert result.returncode == 0
    assert "\x1b[" not in result.stdout and "ST005" in result.stdout


def _tree(folder):
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in folder.rglob("*")
        if p.is_file() and "dist" not in p.relative_to(folder).parts
    }


def test_fresh_scaffold_exports_syncs_and_plans_publishing(tmp_path):
    root = tmp_path / "my-course"
    assert run("init", str(root)).returncode == 0
    before = _tree(root)
    code, payload = run_json("export", cwd=root)
    assert code == 0, payload["diagnostics"]
    assert payload["data"]["archive"] == "dist/archives/my-course-student.zip"
    assert _tree(root) == before  # sources are never changed
    student = tmp_path / "my-course-student"
    student.mkdir()
    code, payload = run_json("export", "--to", str(student), cwd=root)
    assert code == 0
    assert (student / "modules/introduction/notes/hello.py").is_file()
    assert not (student / "course.yaml").exists()
    code, payload = run_json("publish", "--dry-run", "--owner", "someone", cwd=root)
    assert code == 0 and payload["data"]["created"] == []
    assert _tree(root) == before
    assert (root / ".github/workflows/delivery.yml").is_file()


def test_zip_stored_solutions_do_not_ship_by_default(tmp_path):
    code, payload = run_json("export", "--dry-run", "--root", str(COURSES / "zip-solutions"))
    assert code == 0
    assert not [f for f in payload["data"]["files"] if "solution" in f["path"]]


def test_explain_needs_a_rule_or_all():
    assert run("explain").returncode == 2
    result = run("explain", "--all")
    assert result.returncode == 0 and result.stdout.startswith("# Rules")
