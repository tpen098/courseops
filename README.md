# courseops

[![CI](https://github.com/tpen098/courseops/actions/workflows/ci.yml/badge.svg)](https://github.com/tpen098/courseops/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/courseops)](https://pypi.org/project/courseops/)
[![Python](https://img.shields.io/pypi/pyversions/courseops)](https://pypi.org/project/courseops/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

Keep a programming course in Git and let one command tell you whether it is
ready to teach. courseops checks the structure and links, runs every example
and reference solution, builds the Slidev decks, and exports exactly the files
students should get.

**Documentation:** <https://tpen098.github.io/courseops/>

## Install

```bash
pip install courseops
# or
uv tool install courseops
```

Python 3.12 or newer. The command is `course`.

## Quickstart

```bash
course init my-course     # a course that passes its checks, with CI workflows
cd my-course
course add loops          # a new module, listed in course.yaml
course check              # static checks; never runs course code
course test               # runs examples and assesses solutions with your Python
course export             # slide PDFs and the student archive in dist/
```

A course is a folder with a `course.yaml`, a `README.md`, and one folder per
module under `modules/`:

```yaml
# course.yaml
version: 1

course:
  id: my-course
  name: My Course
  language: python

modules:
  - introduction
  - loops
```

```yaml
# modules/01-introduction/module.yaml
title: Introduction
duration: 60

objectives:
  - Print text.

examples:
  - id: hello
    file: notes/hello.py
    stdout: "Hello, world!\n"
```

## Commands

| Command | What it does |
| --- | --- |
| `course init DEST` | Create a minimal course, with GitHub Actions workflows for checks and student delivery |
| `course add ID` | Add a module folder and list it in `course.yaml` |
| `course info` | Show modules in order, minutes, prerequisites, exercises and decks |
| `course check` | Static checks of structure, manifests, links, declared files, Python syntax and slide sources |
| `course test` | Run examples and assess every reference solution with the course's Python |
| `course build` | Build Slidev decks; `--visual` checks every slide in a browser |
| `course export` | Make slide PDFs and an allowlist-only student archive, or sync a student repository with `--to` |
| `course publish` | Create the private authoring and public student repositories with your `gh` CLI |
| `course migrate --dry-run` | Report what an existing course needs to change; writes nothing |
| `course explain RULE` | Explain a rule and how to fix it |

Every command takes `--root PATH` and most print one JSON document with
`--format json`, for scripts, CI and agents. Exit codes: 0 passed, 1 course
problems found, 2 invalid manifest or invocation, 3 a missing tool.

See the [documentation](https://tpen098.github.io/courseops/) for the
tutorial, every manifest key, slides, student delivery and the rule reference.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
