# Installation

## What you need

| For | You need |
| --- | --- |
| `init`, `add`, `info`, `check`, `explain`, `export` without slides, `migrate` | Python 3.12 or newer |
| `test` | The Python your course uses, set by `python.command` (default `python`), with pytest when the course has exercises or `pytest` examples |
| `build`, and PDFs in `export` | Node.js 22 or newer, and `npm install` in the slides folder with `@slidev/cli` and the deck's theme |
| `build --visual` and PDF export | `playwright-chromium` in the slides folder and its browser: `npx playwright install chromium` |
| `publish` | The [GitHub CLI](https://cli.github.com), signed in with `gh auth login`, and Git |

courseops installs none of these for you. The package is `courseops`; the
command it installs is `course`.

```bash
pip install courseops
# or
uv tool install courseops
course --version
```

## Troubleshooting

| Message | What to do |
| --- | --- |
| `no course.yaml found` | Run the command inside the course, or pass `--root PATH` |
| `pytest is not installed` (exit 3) | Install pytest into the Python that `python.command` names |
| `Slidev is not installed in slides/` (exit 3) | Run `npm install` in the slides folder |
| `The theme ... was not found` | Add the theme package to `slides/package.json` and install it |
| `Code snippet path escapes the project root` | Keep snippet files under the slides folder (SL003 also reports this) |
| `Playwright is not installed` or `cannot launch the browser` (exit 3) | Add `playwright-chromium` and run `npx playwright install chromium` |
| `'gh' is not signed in` (exit 3) | Run `gh auth login` |
| `... already exists; choose another name` | Pick other names with `--author-repo` and `--student-repo` |

Every finding has a rule ID: `course explain RULE` says what it means and how to
fix it.
