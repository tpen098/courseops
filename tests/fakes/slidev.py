"""A stand-in for the Slidev command, so builds are tested without Node.

It understands ``build DECK --out DIR`` and ``export DECK --format pdf --output
FILE``. A deck containing ``fake-slidev: fail`` fails like a broken deck, and
one containing ``fake-slidev: empty`` exits cleanly without writing anything.
A deck containing ``fake-slidev: reload`` fails its first export, as when Vite
reloads the page mid-export, and works after that.
"""

import sys
import time
from pathlib import Path


def option(args, name):
    return args[args.index(name) + 1]


def main(args):
    command, deck = args[0], Path(args[1])
    text = deck.read_text(encoding="utf-8")
    if "fake-slidev: fail" in text:
        print(f"Error: [vite] failed to parse {deck.name} at slide 2", file=sys.stderr)
        return 1
    if "fake-slidev: empty" in text:
        return 0
    marker = deck.with_name(f".{deck.name}.reloaded")
    if command == "export" and "fake-slidev: reload" in text and not marker.exists():
        marker.write_text("", encoding="utf-8")
        print("[vite] new dependencies optimized, reloading page", file=sys.stderr)
        return 1
    if command == "build":
        out = Path(option(args, "--out"))
        out.mkdir(parents=True, exist_ok=True)
        page = f"<html>{deck.stem} cwd={Path.cwd().name}</html>\n"
        (out / "index.html").write_text(page, encoding="utf-8")
    elif command == "export":
        clicks = b"\n%with-clicks" if "--with-clicks" in args else b""
        # Like Chromium, stamp the time of the export and a fresh file ID.
        stamp = time.strftime("%Y%m%d%H%M%S").encode() + f"{time.time_ns() % 997:03d}".encode()
        info = (
            b"\n<< /CreationDate (D:" + stamp[:14] + b"+00'00') /ModDate (D:" + stamp[:14] + b") >>"
        )
        ident = b"\n/ID [<" + stamp.hex().encode() + b"><" + stamp.hex().encode() + b">]"
        pdf = b"%PDF-1.4\n" + text.encode("utf-8") + clicks + info + ident + b"\n%%EOF\n"
        Path(option(args, "--output")).write_bytes(pdf)
    else:
        print(f"unknown command {command}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
