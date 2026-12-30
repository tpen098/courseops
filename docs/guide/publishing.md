# Creating the repositories with `course publish`

`course publish` creates a course's two GitHub repositories with your own,
signed-in [GitHub CLI](https://cli.github.com). It runs only when you call it;
nothing else in the toolkit creates or changes repositories.

```bash
course publish --dry-run                 # print the steps; change nothing
course publish                           # under your gh account
course publish --owner my-school         # under an organization
course publish --author-repo intro-src --student-repo intro --student-private
course init my-course --publish          # scaffold, then publish
```

By default it creates:

- `<course-id>-slides`, private, from the course folder: everything,
  including slides, solutions and private tests;
- `<course-id>`, public, holding the student export, the same files that
  `course export --to` syncs.

## What it does

1. Checks that `gh` is installed and signed in (exit 3 if not), that neither
   repository exists, and that the course folder has no `origin` remote and no
   uncommitted changes (exit 2 if any does).
2. Previews the student export and stops on any problem it finds.
3. Sets `distribution.student_repo` in `course.yaml`, so the delivery workflow
   knows where to sync, and commits the course folder, running `git init`
   first when it is not a repository yet.
4. Creates the private authoring repository and pushes it.
5. Exports the student files into a new folder and creates the student
   repository from it.

It never changes an existing repository's visibility or settings and stores
no token. If a step fails after the authoring repository was created, the
message says so; fix the cause and create the student repository with
`course export --to` and `gh repo create`.

## The last step is yours

The delivery workflow needs a token to open pull requests in the student
repository. Create a fine-grained personal access token with read and write
access to contents and pull requests on the student repository, then store it
in the authoring repository:

```bash
gh secret set STUDENT_REPO_TOKEN --repo owner/my-course-slides
```
