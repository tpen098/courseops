"""Slidev source scanning, deck checks, builds and PDF export."""

import os
import re
import sys

import pytest
from cli import COURSES, run_json
from conftest import install_fake

from courseops.adapters.slidev.build import build_site, export_pdf, make_reproducible
from courseops.adapters.slidev.sources import SourceReference, deck_references
from courseops.building.runner import BuildOptions, run_build
from courseops.models.result import ExitCode


def refs(text):
    return list(deck_references(text))


def test_finds_parts_in_frontmatter_and_snippets_from_the_project_root():
    text = (
        "---\ntitle: T\n---\n\n# A\n\n---\nlayout: x\nsrc: ./part.md\n---\n\n"
        "<<< @/code.py#start {2}\n"
    )
    assert refs(text) == [
        SourceReference(9, "part", "./part.md", False),
        SourceReference(12, "snippet", "code.py", True),
    ]


def test_part_path_starting_with_a_slash_starts_at_the_slides_folder():
    expected = [SourceReference(2, "part", "parts/a.md", True)]
    assert refs("---\nsrc: '/parts/a.md'\n---\n") == expected


def test_ignores_code_blocks_relative_snippets_and_slide_content():
    text = (
        "```md\n---\nsrc: ./no.md\n---\n<<< @/no.py\n```\n<<< ./relative.py\n---\n# src: no\n---\n"
    )
    assert refs(text) == []


def snapshot(folder):
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in folder.rglob("*")
        if p.is_file() and "node_modules" not in p.parts and "dist" not in p.parts
    }


def build(root, *decks):
    return run_build(BuildOptions(root=root, decks=decks))


def test_course_without_presentations_skips_the_build():
    result = build(COURSES / "python-only")
    assert result.exit_code is ExitCode.OK
    assert result.data["decks"] == []
    assert "no presentations" in result.data["skipped"]


def test_missing_slidev_is_a_tooling_failure():
    result = build(COURSES / "with-slides")
    assert result.exit_code is ExitCode.TOOLING
    assert "npm install" in result.tooling


def test_builds_each_deck_into_dist_without_touching_sources(fixture_copy, fake_slidev):
    root = fixture_copy("with-slides")
    fake_slidev(root / "slides")
    before = snapshot(root)
    result = build(root)
    assert result.exit_code is ExitCode.OK, result.diagnostics
    [deck] = result.data["decks"]
    assert deck["status"] == "built"
    assert deck["output"] == "dist/presentations/basics"
    assert (root / "dist/presentations/basics/index.html").stat().st_size > 0
    assert [p.name for p in (root / "dist/presentations").iterdir()] == ["basics"]
    assert snapshot(root) == before


def test_broken_deck_fails_with_slidev_output_and_others_are_skipped(fixture_copy, fake_slidev):
    root = fixture_copy("broken-slides")
    fake_slidev(root / "slides")
    result = build(root)
    assert result.exit_code is ExitCode.FAILED
    status = {d["id"]: d["status"] for d in result.data["decks"]}
    assert status == {"missing": "skipped", "fails": "failed"}
    [failure] = [d for d in result.diagnostics if d.rule == "SL001"]
    assert failure.item == "fails"
    assert failure.path == "slides/fails.md"
    assert "failed to parse fails.md" in failure.message
    assert not (root / "dist/presentations/fails").exists()


def test_selecting_a_deck_builds_only_that_one(fixture_copy, fake_slidev):
    root = fixture_copy("broken-slides")
    fake_slidev(root / "slides")
    result = build(root, "fails")
    assert [d["id"] for d in result.data["decks"]] == ["fails"]
    assert build(root, "nope").exit_code is ExitCode.INVALID


def test_pdf_export_writes_a_real_pdf_and_replaces_the_old_one(fixture_copy, fake_slidev):
    root = fixture_copy("with-slides")
    slides = root / "slides"
    fake_slidev(slides)
    target = root / "dist/presentations/basics.pdf"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"old")
    output = export_pdf(slides, "basics.md", target)
    assert output.error is None
    assert target.read_bytes().startswith(b"%PDF-")
    assert output.size == target.stat().st_size
    assert sorted(p.name for p in target.parent.iterdir()) == ["basics.pdf"]


def test_export_that_writes_nothing_fails_and_keeps_no_partial_file(fixture_copy, fake_slidev):
    root = fixture_copy("with-slides")
    slides = root / "slides"
    fake_slidev(slides)
    (slides / "basics.md").write_text("# Empty\n<!-- fake-slidev: empty -->\n", encoding="utf-8")
    target = root / "dist/presentations/basics.pdf"
    output = export_pdf(slides, "basics.md", target)
    assert output.path is None
    assert "wrote no PDF" in output.error
    assert list(target.parent.iterdir()) == []
    site = build_site(slides, "basics.md", root / "dist/presentations/basics")
    assert "no index.html" in site.error


def test_cli_build_reports_decks_as_json(fixture_copy, fake_slidev):
    root = fixture_copy("with-slides")
    fake_slidev(root / "slides")
    code, payload = run_json("build", "--root", str(root))
    assert code == 0
    assert payload["data"]["decks"][0]["status"] == "built"


def test_failure_message_keeps_error_lines_and_drops_stack_frames():
    from courseops.adapters.slidev.build import _tail

    output = "building\nError: Code snippet path escapes the project root\n    at build (x.mjs:1)\n"
    assert _tail(output) == "Error: Code snippet path escapes the project root"
    colored = "\x1b[31mBuild failed with 1 error:\x1b[39m\n[vite] Could not load /images/gone.svg\n"
    assert _tail(colored) == "Build failed with 1 error:\n[vite] Could not load /images/gone.svg"
    assert _tail("one\ntwo\n") == "one\ntwo"


@pytest.fixture
def visual_course(fixture_copy, fake_slidev, tmp_path, monkeypatch):
    root = fixture_copy("with-slides")
    fake_slidev(root / "slides")
    bin_dir = tmp_path / "node-bin"
    install_fake(bin_dir, "node")
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")

    def mark(marker=""):
        deck = root / "slides" / "basics.md"
        deck.write_text(deck.read_text(encoding="utf-8") + f"\n<!-- {marker} -->\n", "utf-8")
        return root

    return mark


def visual(root):
    return run_build(BuildOptions(root=root, visual=True))


def test_visual_check_passes_a_clean_deck(visual_course):
    result = visual(visual_course())
    assert result.exit_code is ExitCode.OK, result.diagnostics
    assert result.data["decks"][0]["slides"] == 2
    assert result.data["decks"][0]["slides_with_problems"] == 0


def test_overflow_is_a_warning_with_a_screenshot(visual_course):
    root = visual_course("fake-visual: overflow")
    result = visual(root)
    assert result.exit_code is ExitCode.OK
    [warning] = result.diagnostics
    assert warning.rule == "SL002" and warning.path == "slides/basics.md"
    assert "slide 2" in warning.message
    assert "dist/reports/screenshots/basics/2.png" in warning.message
    assert (root / "dist/reports/screenshots/basics/2.png").is_file()


def test_intentional_overflow_can_be_suppressed_for_a_deck(visual_course):
    root = visual_course("fake-visual: overflow")
    manifest = root / "course.yaml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + "\nchecks:\n  ignore:\n    - rule: SL002\n      path: slides/basics.md\n"
        "      reason: The long listing scrolls on purpose.\n",
        encoding="utf-8",
    )
    result = visual(root)
    assert [d.suppressed for d in result.diagnostics] == ["The long listing scrolls on purpose."]


def test_missing_image_in_the_browser_fails(visual_course):
    result = visual(visual_course("fake-visual: missing-image"))
    assert result.exit_code is ExitCode.FAILED
    assert [d.rule for d in result.diagnostics] == ["SL003"]


def test_missing_playwright_or_node_is_a_tooling_failure(visual_course, tmp_path, monkeypatch):
    root = visual_course("fake-visual: no-playwright")
    assert visual(root).exit_code is ExitCode.TOOLING
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    result = visual(root)
    assert result.exit_code is ExitCode.TOOLING
    assert "Node.js" in result.tooling


def test_deck_in_a_subfolder_runs_from_that_folder(fixture_copy, fake_slidev):
    root = fixture_copy("with-slides")
    slides = root / "slides"
    fake_slidev(slides)
    theme = slides / "theme"
    (theme / "public" / "images").mkdir(parents=True)
    (theme / "public" / "images" / "logo.svg").write_text("<svg/>", encoding="utf-8")
    (theme / "snippets").mkdir()
    (theme / "snippets" / "hello.py").write_text("print('hi')\n", encoding="utf-8")
    (theme / "day-01.md").write_text(
        "---\ntheme: default\n---\n# Day 1\n\n"
        "![Logo](/images/logo.svg)\n\n<<< @/snippets/hello.py\n",
        encoding="utf-8",
    )
    manifest = root / "course.yaml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace("file: basics.md", "file: theme/day-01.md"),
        encoding="utf-8",
    )
    code, payload = run_json("check", "--root", str(root))
    assert code == 0, payload["diagnostics"]
    result = build(root)
    assert result.exit_code is ExitCode.OK, result.diagnostics
    page = (root / "dist/presentations/basics/index.html").read_text(encoding="utf-8")
    assert "day-01 cwd=theme" in page


def test_with_clicks_gives_every_click_step_a_page(fixture_copy, fake_slidev):
    from courseops.building.runner import BuildOptions, run_build

    root = fixture_copy("with-slides")
    fake_slidev(root / "slides")
    pdf = root / "dist/presentations/basics.pdf"
    assert run_build(BuildOptions(root=root), kind="pdf").exit_code is ExitCode.OK
    assert b"%with-clicks" not in pdf.read_bytes()
    manifest = root / "course.yaml"
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text(
        text.replace("  directory: slides\n", "  directory: slides\n  with_clicks: true\n")
    )
    assert run_build(BuildOptions(root=root), kind="pdf").exit_code is ExitCode.OK
    assert b"%with-clicks" in pdf.read_bytes()
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace(
            "      file: basics.md\n", "      file: basics.md\n      with_clicks: false\n"
        )
    )
    assert run_build(BuildOptions(root=root), kind="pdf").exit_code is ExitCode.OK
    assert b"%with-clicks" not in pdf.read_bytes()


def test_export_runs_once_more_when_the_first_run_stops(fixture_copy, fake_slidev):
    root = fixture_copy("with-slides")
    slides = root / "slides"
    fake_slidev(slides)
    deck = slides / "basics.md"
    deck.write_text(deck.read_text(encoding="utf-8") + "\n<!-- fake-slidev: reload -->\n", "utf-8")
    output = export_pdf(slides, "basics.md", root / "dist/presentations/basics.pdf")
    assert output.error is None
    assert output.path.read_bytes().startswith(b"%PDF-")


def test_export_that_keeps_failing_reports_the_error(fixture_copy, fake_slidev):
    root = fixture_copy("broken-slides")
    slides = root / "slides"
    fake_slidev(slides)
    output = export_pdf(slides, "fails.md", root / "dist/presentations/fails.pdf")
    assert output.path is None
    assert "failed to parse fails.md" in output.error


def test_exported_pdfs_are_reproducible(fixture_copy, fake_slidev):
    root = fixture_copy("with-slides")
    slides = root / "slides"
    fake_slidev(slides)
    target = root / "dist/presentations/basics.pdf"
    target.parent.mkdir(parents=True)
    first = export_pdf(slides, "basics.md", target)
    data = target.read_bytes()
    second = export_pdf(slides, "basics.md", target)
    assert first.error is None and second.error is None
    assert target.read_bytes() == data
    assert b"/CreationDate (D:19800101000000+00'00')" in data
    assert b"/ModDate (D:19800101000000)" in data
    assert re.search(rb"/ID \[<0+><0+>\]", data)


def test_make_reproducible_keeps_every_byte_offset():
    raw = b"%PDF-1.7\n<< /CreationDate (D:20261231120000+08'00') >>\n/ID [<abc123><DEF456>]\n"
    fixed = make_reproducible(raw)
    assert len(fixed) == len(raw)
    assert (
        fixed
        == b"%PDF-1.7\n<< /CreationDate (D:19800101000000+08'00') >>\n/ID [<000000><000000>]\n"
    )


FAKE_QPDF = """#!/bin/sh
for last; do :; done
for arg; do [ "$arg" = "$last" ] && break; input="$arg"; done
if [ "$1" = "--object-streams=disable" ]; then
    [ "$FAIL" = first ] && exit 2
    cp "$input" "$last"
else
    [ "$FAIL" = second ] && exit 2
    { cat "$input"; printf '%%packed'; } > "$last"
fi
"""


@pytest.mark.skipif(sys.platform == "win32", reason="the fake qpdf is a shell script")
@pytest.mark.parametrize("fail", ["", "first", "second"])
def test_qpdf_unpacks_fixes_and_packs_the_pdf(
    fixture_copy, fake_slidev, tmp_path, monkeypatch, fail
):
    root = fixture_copy("with-slides")
    slides = root / "slides"
    fake_slidev(slides)
    tools = tmp_path / "bin"
    tools.mkdir()
    (tools / "qpdf").write_text(FAKE_QPDF, encoding="utf-8")
    (tools / "qpdf").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAIL", fail)
    target = root / "dist/presentations/basics.pdf"
    target.parent.mkdir(parents=True)
    output = export_pdf(slides, "basics.md", target)
    assert output.error is None
    data = target.read_bytes()
    assert data.startswith(b"%PDF-")
    assert b"/CreationDate (D:19800101000000+00'00')" in data
    assert data.endswith(b"%packed") is (fail == "")
    assert sorted(p.name for p in target.parent.iterdir()) == ["basics.pdf"]
