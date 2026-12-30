# Tutorial: a first course

This walks through a small course from nothing to a student archive. Every
command here runs in the test suite, so it matches what the tool does.

Create a course and look at it:

```bash
course init python-intro --name "Python Intro"
cd python-intro
course info
course check
```

`init` writes `course.yaml`, a README, one module with a runnable example, and
GitHub Actions workflows. Add a second module after the first:

```bash
course add loops --after introduction --duration 90
course check
```

Give the new module an example. Write the program and declare what it prints:

```bash
mkdir -p modules/loops/notes
printf 'for n in range(3):\n    print(n)\n' > modules/loops/notes/count.py
cat >> modules/loops/module.yaml <<'YAML'

examples:
  - id: count
    file: notes/count.py
    stdout: "0\n1\n2\n"
YAML
course test
```

`course test` runs both examples with your Python and compares their output.
Change `stdout` to something else and run it again to see a failure.

Now see what students would receive, then make the archive:

```bash
course export --dry-run
course export
```

The archive is in `dist/archives/`, with a manifest of every file and its hash
in `dist/reports/export-manifest.json`. Manifests, solutions and private tests
never ship; see [distribution](../guide/distribution.md).

When you are ready to put the course on GitHub, `course publish --dry-run`
shows what [publishing](../guide/publishing.md) would create.
