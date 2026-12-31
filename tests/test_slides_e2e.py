"""Real Slidev and a real browser, run by the CI job that installs them.

Set COURSE_SLIDES_E2E to a copy of the ``with-slides`` fixture whose slides
folder has ``@slidev/cli``, ``@slidev/theme-default`` and
``playwright-chromium`` installed. Skipped otherwise.
"""

import os
from pathlib import Path

import pytest

from courseops.building.runner import BuildOptions, run_build
from courseops.distribution.runner import ExportOptions, run_export
from courseops.models.result import ExitCode

ROOT = os.environ.get("COURSE_SLIDES_E2E")
pytestmark = pytest.mark.skipif(not ROOT, reason="needs Slidev and a browser; see CI")

LONG_CODE = "\n".join(
    f"total = total + {n}  # line {n} of a listing that is far too long" for n in range(60)
)
RUNTIME_IMAGE = """<img :src="'/images/' + 'gone.svg'" alt="gone">\n"""
DECKS = {
    "overflow": (
        f"---\ntitle: Overflow\n---\n\n# Fits\n\n---\n\n# Too long\n\n```python\n{LONG_CODE}\n```\n"
    ),
    # Built at run time, so the bundler cannot see it is missing; the browser can.
    "image": "---\ntitle: Image\n---\n\n# Missing\n\n" + RUNTIME_IMAGE,
    "broken": "---\ntitle: Broken\n---\n\n# Broken\n\n<div>\n  <span>never closed\n",
}


@pytest.fixture(scope="module")
def course():
    root = Path(ROOT)
    for deck, text in DECKS.items():
        (root / "slides" / f"{deck}.md").write_text(text, encoding="utf-8")
    manifest = root / "course.yaml"
    text = manifest.read_text(encoding="utf-8")
    if "id: overflow" not in text:
        extra = "".join(
            f"    - id: {deck}\n      file: {deck}.md\n      modules:\n        - basics\n"
            for deck in DECKS
        )
        manifest.write_text(text.rstrip("\n") + "\n" + extra, encoding="utf-8")
    return root


def build(root, deck, visual=True):
    return run_build(BuildOptions(root=root, decks=(deck,), visual=visual))


def test_a_correct_deck_builds_and_has_no_layout_problems(course):
    result = build(course, "basics")
    assert result.exit_code is ExitCode.OK, [d.message for d in result.diagnostics]
    deck = result.data["decks"][0]
    assert deck["slides"] >= 2 and deck["slides_with_problems"] == 0
    assert (course / "dist/presentations/basics/index.html").stat().st_size > 0


def test_overflow_is_found_on_the_long_slide_only(course):
    result = build(course, "overflow")
    found = [d for d in result.diagnostics if d.rule == "SL002"]
    assert found, [d.message for d in result.diagnostics]
    assert all("slide 2" in d.message for d in found)


def test_an_image_that_fails_to_load_is_reported(course):
    result = build(course, "image")
    assert result.exit_code is ExitCode.FAILED
    messages = [d.message for d in result.diagnostics]
    assert any("gone.svg" in m for m in messages), messages


def test_a_broken_deck_fails_with_slidevs_error(course):
    result = build(course, "broken", visual=False)
    assert result.exit_code is ExitCode.FAILED
    [failure] = [d for d in result.diagnostics if d.rule == "SL001"]
    assert "error" in failure.message.lower()


def test_pdf_export_writes_a_nonempty_pdf(course):
    result = run_export(ExportOptions(root=course, kind="slides"))
    pdfs = {d["id"]: d for d in result.data["decks"]}
    assert pdfs["basics"]["status"] == "built", [d.message for d in result.diagnostics]
    pdf = course / "dist/presentations/basics.pdf"
    assert pdf.read_bytes().startswith(b"%PDF-") and pdf.stat().st_size > 1000


def test_an_unchanged_deck_exports_to_the_same_bytes(course):
    pdf = course / "dist/presentations/basics.pdf"
    exported = []
    for _ in range(2):
        result = run_export(ExportOptions(root=course, kind="slides"))
        assert result.exit_code is ExitCode.OK, [d.message for d in result.diagnostics]
        exported.append(pdf.read_bytes())
    assert exported[0] == exported[1]
