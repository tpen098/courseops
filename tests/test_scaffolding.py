"""``course init`` and ``course add``: generated courses pass, nothing is overwritten."""

import subprocess
import sys
import textwrap

import pytest

from courseops.checks.runner import CheckOptions, run_check
from courseops.config.validate import load_course_manifest
from courseops.models.result import ExitCode
from courseops.scaffolding.create import ScaffoldError, add_module, init_course


def test_init_writes_a_course_that_passes_check(tmp_path):
    root = tmp_path / "Intro to Python"
    written = init_course(root)
    assert (root / ".github" / "workflows" / "checks.yml") in written
    assert (root / ".github" / "workflows" / "delivery.yml") in written
    assert load_course_manifest(root / "course.yaml").course.id == "intro-to-python"
    result = run_check(CheckOptions(root=root))
    assert result.exit_code is ExitCode.OK and not result.diagnostics


def test_init_options_and_refusals(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    init_course(empty, course_id="demo", name="Demo: Part 1", workflows=False)
    assert load_course_manifest(empty / "course.yaml").course.name == "Demo: Part 1"
    assert not (empty / ".github").exists()
    with pytest.raises(ScaffoldError, match="not an empty folder"):
        init_course(empty)
    with pytest.raises(ScaffoldError, match="not a valid course ID"):
        init_course(tmp_path / "x", course_id="Bad ID")


def test_add_appends_and_inserts_keeping_the_rest(tmp_path):
    root = tmp_path / "c"
    init_course(root, workflows=False)
    manifest = root / "course.yaml"
    manifest.write_text(manifest.read_text() + "# keep this comment\n", encoding="utf-8")
    add_module(root, "loops")
    add_module(root, "variables", after="introduction", title="Names", duration=45)
    text = manifest.read_text(encoding="utf-8")
    assert "# keep this comment" in text
    assert load_course_manifest(manifest).modules == ["introduction", "variables", "loops"]
    assert 'title: "Names"' in (root / "modules" / "variables" / "module.yaml").read_text()
    result = run_check(CheckOptions(root=root))
    assert result.exit_code is ExitCode.OK
    assert sorted(d.rule for d in result.diagnostics) == ["CR001", "CR001"]


def test_add_follows_numbered_folders(fixture_copy):
    root = fixture_copy("numbered-modules")
    assert add_module(root, "wrap-up").folder.name == "05-wrap-up"
    assert add_module(root, "warm-up", after="introduction").folder.name == "02-warm-up"


@pytest.mark.parametrize(
    ("module_id", "after", "message"),
    [
        ("introduction", None, "already listed"),
        ("Bad", None, "not a valid module ID"),
        ("loops", "nope", "not listed"),
    ],
)
def test_add_refusals(tmp_path, module_id, after, message):
    root = tmp_path / "c"
    init_course(root, workflows=False)
    before = (root / "course.yaml").read_text()
    with pytest.raises(ScaffoldError, match=message):
        add_module(root, module_id, after)
    assert (root / "course.yaml").read_text() == before


def test_add_refuses_existing_folder_and_flow_lists(tmp_path):
    root = tmp_path / "c"
    init_course(root, workflows=False)
    (root / "modules" / "02-loops").mkdir()
    with pytest.raises(ScaffoldError, match="already exists"):
        add_module(root, "loops")
    manifest = root / "course.yaml"
    manifest.write_text(
        manifest.read_text().replace("modules:\n  - introduction", "modules: [introduction]")
    )
    with pytest.raises(ScaffoldError, match="one line"):
        add_module(root, "functions")
    assert not (root / "modules" / "functions").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="the workflow step runs in bash on Linux")
def test_checks_workflow_installs_root_and_module_requirements(tmp_path):
    root = tmp_path / "course"
    init_course(root)
    workflow = (root / ".github/workflows/checks.yml").read_text(encoding="utf-8")
    step = workflow.split("- name: Install the course's Python dependencies")[1]
    script = step.split("run: |\n", 1)[1].split("\n      - name:")[0]
    (root / "requirements.txt").write_text("flask\n", encoding="utf-8")
    (root / "modules/01-introduction").mkdir(parents=True, exist_ok=True)
    (root / "modules/01-introduction/requirements.txt").write_text("requests\n", encoding="utf-8")
    log = tmp_path / "pip.log"
    stub = f'python() {{ echo "$*" >> "{log}"; }}\n'
    subprocess.run(["bash", "-euc", stub + textwrap.dedent(script)], cwd=root, check=True)
    assert log.read_text(encoding="utf-8").splitlines() == [
        "-m pip install pytest",
        "-m pip install -r requirements.txt",
        "-m pip install -r modules/01-introduction/requirements.txt",
    ]


def test_delivery_workflow_syncs_outside_the_course_repository(tmp_path):
    root = tmp_path / "course"
    init_course(root)
    workflow = (root / ".github/workflows/delivery.yml").read_text(encoding="utf-8")
    assert 'mv student "$RUNNER_TEMP/student"' in workflow
    assert 'course export --to "$RUNNER_TEMP/student"' in workflow
    assert "working-directory: ${{ runner.temp }}/student" in workflow
    assert "--to student\n" not in workflow
