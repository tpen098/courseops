"""A stand-in for ``node visual.mjs``, so the browser check is tested without a browser.

It reads the deck source named after the built site folder, in the slides
folder it runs from, and reports what its markers ask for:
``fake-visual: overflow``, ``fake-visual: missing-image`` and
``fake-visual: no-playwright``.
"""

import json
import sys
from pathlib import Path


def main(args):
    _script, site, shots = args[:3]
    text = Path(f"{Path(site).name}.md").read_text(encoding="utf-8")
    if "fake-visual: no-playwright" in text:
        print("Playwright is not installed in the slides folder", file=sys.stderr)
        return 3
    slides = [
        {"number": n, "overflow": [], "missing_images": [], "errors": [], "screenshot": None}
        for n in (1, 2)
    ]
    if "fake-visual: overflow" in text:
        slides[1]["overflow"] = ["pre.shiki extends 40px past the slide"]
    if "fake-visual: missing-image" in text:
        slides[0]["missing_images"] = ["/images/gone.svg"]
    for slide in slides:
        if slide["overflow"] or slide["missing_images"]:
            Path(shots).mkdir(parents=True, exist_ok=True)
            shot = Path(shots) / f"{slide['number']}.png"
            shot.write_bytes(b"\x89PNG fake")
            slide["screenshot"] = str(shot)
    print(json.dumps({"slides": slides}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
