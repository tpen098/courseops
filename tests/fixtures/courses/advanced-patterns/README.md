# Advanced Patterns

Fixture: a valid course using less common patterns. Every file parses, all checks pass, and every
example and solution passes `course test`.

| ID | Pattern | Expected result |
| --- | --- | --- |
| `parametrize-demo` | `pytest` example, all tests pass | Pass |
| `failing-demo` | `pytest` example with `expect_failures: 1` | Pass, exactly one test fails |
| `library-app` | Folder starter, two folder solutions, folder tests that import the package by name | Pass for both solutions |
| `test-the-validator` | `mode: write-tests` with a `target` | Pass |
| Course | `distribution.solutions: zip` | Student export includes `solution.zip` for the module |
