# Bad Examples

Fixture: examples and solutions that must be told apart when `test` runs them.
Static checks pass except for `undeclared_syntax.py` (PY001). Intentional
syntax errors are declared with `syntax_error: true` on the example or the
exercise.

| ID | What happens | Expected result |
| --- | --- | --- |
| `wrong-exception` | Raises `KeyError`, declared `ValueError` | PY002 |
| `wrong-output` | Prints `4`, declared `5` | PY002 |
| `unexpected-exit` | Calls `sys.exit(3)`, declared to succeed | PY002 |
| `endless` | Loops forever, 1 second timeout | PY004 |
| `undeclared-syntax` | Does not parse, no declaration | PY001 |
| `intended-syntax` | Does not parse, declared `syntax_error: true` | Pass, never executed |
| `intended-indentation` | Indentation error, declared `syntax_error: true` | Pass, never executed |
| `fix-the-prints` exercise | Starter does not parse on purpose, declared | Pass |
| `double` exercise | `double_v2.py` returns `n + n + 1` | EX002 for that alternative only |
| `sum-loop` exercise | `sum_loop_v2.py` uses `sum()`, forbidden by an AST rule | PY003 |
