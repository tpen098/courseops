# Slides with `course build`

Slides are optional. A course that declares no `presentations` in
`course.yaml` skips every slide step and still checks, tests and exports.

```yaml
presentations:
  engine: slidev
  directory: slides      # the Slidev project
  decks:
    - id: basics
      file: basics.md    # slides/basics.md
      modules: [basics]  # modules the deck covers
```

A deck may sit in a subfolder of the Slidev project, such as
`file: theme/day-01.md`. Slidev treats the folder of a deck's file as the
deck's own root: it runs from there, `@/` and `/public` mean that folder, and
the Slidev command still comes from `slides/node_modules`.

## What `course check` looks at

Without running Slidev, `course check` follows each deck and the slide parts
it imports, and reports (SL003) any that is missing:

- slide parts: `src: ./parts/intro.md` in a slide's frontmatter, relative to
  the file, or `src: /parts/intro.md` from the deck's folder;
- code snippets: `<<< @/snippets/hello.py`, where `@` is the deck's folder.
  Slidev refuses snippets outside that folder, so keep the files a deck shows
  under it;
- images: `![Diagram](/images/diagram.svg)` from the deck folder's `public/`,
  or a relative path from the file.

Slide parts and images must stay inside the course, and snippets inside the
deck's folder. Dynamic expressions and
Vue components are not checked.

## Click steps in PDFs

A PDF has no animation, so by default each slide is one page in its final
state. Set `with_clicks: true` under `presentations` to give every click step
its own page, or set it on one deck to override the course setting:

```yaml
presentations:
  engine: slidev
  with_clicks: true
  decks:
    - id: day-1
      file: day-01.md
    - id: reference
      file: reference.md
      with_clicks: false   # this deck stays one page per slide
```

## Building and exporting

```bash
course build                 # every deck, as a static site
course build --deck basics   # one deck
course export --kind slides  # every deck as a PDF
```

Builds go to `dist/presentations/<deck>/` and PDFs to
`dist/presentations/<deck>.pdf`. Each result is written next to its target
first and moved into place only when it is complete and nonempty, so a failed
run leaves the earlier output as it was. Sources are never changed.

The tool runs the course's own Slidev, `slides/node_modules/.bin/slidev`, and
never installs packages. Install them first, in the slides folder:

```bash
cd slides && npm install   # @slidev/cli, plus playwright-chromium for PDFs
```

Without that command the build exits with code 3. A deck that fails to build
is reported as SL001 with the end of Slidev's output, and exits 1; decks with
static problems are skipped. A PDF export that stops is run once more before
it counts as failed, because Vite sometimes reloads the page mid-export when it
finds a new dependency.

## Reproducible PDFs

Install `qpdf` to make exported PDFs reproducible and smaller. Slidev's PDFs
carry the export time and a random ID; with qpdf both are fixed, so a deck
that did not change exports to the same bytes and a student repository sync
leaves its PDF alone. qpdf also packs each file smaller without losing
anything: text stays selectable and pages look the same. Without qpdf, a PDF
keeps its export time. The delivery workflow that `course init` writes
installs qpdf.

## Checking slides in a browser

```bash
course build --visual
```

After each deck builds, `--visual` opens every slide in Chromium at Slidev's
980 by 552 canvas and reports:

- SL002 (warning): an element that extends past the slide, or a code block or
  table whose content is cut off inside its box;
- SL003: an image that did not load;
- SL001: a script error, a console error or a file that failed to load.

Each finding names the deck and slide number, and slides with a finding get a
screenshot in `dist/reports/screenshots/<deck>/`. Only a slide's first state
is measured, not each click step. A finding means the layout is probably
wrong, not certainly.

When a slide overflows on purpose, suppress SL002 for its deck with a reason:

```yaml
checks:
  ignore:
    - rule: SL002
      path: slides/basics.md
      reason: The long listing scrolls on purpose.
```

The check needs Node.js and `playwright-chromium` in the slides folder, with
its browser installed (`npx playwright install chromium`). Without them the
command exits 3. The browser runs the deck's own scripts, so check only decks
you trust.
