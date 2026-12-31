# Fixtures

Tiny synthetic course repositories shared by every test. Grow these rather
than adding one-off fixtures. Each course's own README says what it covers.

Fixture courses are excluded from Ruff and from pytest collection, because
they contain deliberately broken Python and tests that only run under the
toolkit's `candidate` fixture.

| Course | Valid | Covers | Expected rules |
| --- | --- | --- | --- |
| `python-only` | Yes | Two modules, prerequisites, stdin and stdout, an expected exception, a non-executed fragment, alternate solutions in a directory, private tests, a Markdown link and an asset | None |
| `with-slides` | Yes | Optional Slidev deck with an imported part file, a code snippet import and an image | None |
| `zip-solutions` | Yes | Canonical `solution.zip` with a nested helper module | None |
| `advanced-patterns` | Yes | Less common patterns: `pytest` examples with and without `expect_failures`, a folder exercise whose tests import the package, a `write-tests` exercise, opt-in student solution archives | None |
| `student-export` | Yes | Public and private tests with public tests enabled, opt-in solution archives, an extra root file, a module's own `requirements.txt`, an environment file and a key file in student folders, a root file that is not listed | None |
| `numbered-modules` | Yes, with warnings | Optional order prefixes with `-` and `_`, IDs without the prefix, prefixes that disagree with manifest order | ST005 |
| `duplicate-module-ids` | No | Two folders that resolve to the same module ID | ST004 |
| `missing-module` | No | Declared module without a directory, undeclared module directory | ST001, ST002 |
| `invalid-config` | No | Duplicate YAML key, unknown key, negative duration, exercise without solutions or tests | CF001 |
| `invalid-references` | No | Unknown override rule, prerequisite out of order and undeclared, broken link, missing image, missing solution, one valid suppression | CF002, CR002, MD001, AS001, EX001 |
| `bad-examples` | No | Wrong exception, wrong output, unexpected exit, timeout, undeclared and declared syntax errors, a starter that does not parse on purpose, a failing alternate solution, an AST rule | PY001, PY002, PY003, PY004, EX002 |
| `solution-storage` | No | Extra `solution/` wrapper folder inside the archive, both storage formats in one module | EX003 |
| `unsafe-archives` | No | Traversal, absolute path, duplicate entry, symlink and expansion-ratio archives | EX003 |
| `broken-slides` | No | A deck importing a missing slide part, a missing snippet, snippets outside the slides folder and outside the course, and a missing image; a second deck that the tests' fake Slidev fails to build | SL003 |

Fixture tests use the `candidate` fixture described in `docs/testing.md`.

## Archives

`build_archives.py` writes every `solution.zip`. Edit its `ARCHIVES` table and
run it; never edit an archive by hand.

```bash
uv run python tests/fixtures/build_archives.py
```
