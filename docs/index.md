# courseops

courseops keeps a Git-based programming course ready to teach. One command
line tool, `course`, checks that the course is complete and consistent, runs
its examples and reference solutions, builds its slides, and exports exactly
the files students should receive.

```bash
pip install courseops
course init my-course
cd my-course
course check
```

## What it does

- **Checks without running anything.** `course check` validates the manifests,
  module folders, links, images, declared files, Python syntax and Slidev
  sources, and explains every finding with a rule you can look up.
- **Runs the course's code.** `course test` runs each example and compares its
  output, and assesses every reference solution against the exercise's tests,
  with the course's own Python.
- **Builds slides.** `course build` builds Slidev decks with the course's own
  Slidev and can check every slide in a browser for overflow and missing
  images.
- **Delivers to students.** `course export` writes slide PDFs and a student
  archive from an allowlist, so solutions, private tests and manifests never
  ship by accident. It can also sync a public student repository, and the
  workflows `course init` writes do that in CI.

## A course at a glance

```text
my-course/
├── course.yaml            # course name, module order, slides, distribution
├── README.md
├── modules/
│   ├── 01-introduction/
│   │   ├── module.yaml    # title, minutes, objectives, examples, exercises
│   │   ├── notes/
│   │   ├── exercises/
│   │   ├── solutions/     # or solution.zip
│   │   ├── tests/
│   │   └── assets/
│   └── 02-loops/
├── slides/                # optional Slidev project
└── .github/workflows/     # checks and student delivery
```

## Where to go next

- New here: [installation](getting-started/installation.md), then the
  [tutorial](getting-started/tutorial.md).
- Writing a course: [course layout and configuration](guide/configuration.md).
- Looking something up: [commands](reference/commands.md) and
  [rules](reference/rules.md).
