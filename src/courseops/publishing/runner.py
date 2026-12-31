"""``course publish``: create the authoring and student repositories, only when asked.

Steps, in order, each checked before anything changes:

1. ``gh`` is installed and signed in; the owner is known.
2. Neither repository name exists, and the course folder has no ``origin``.
3. ``distribution.student_repo`` in ``course.yaml`` names the student repository.
4. The course folder is a Git repository with that change committed.
5. ``gh repo create`` makes the private authoring repository and pushes it.
6. The student export goes into a new folder, which ``gh repo create`` makes
   the student repository (public unless ``--student-private``).

It never changes an existing repository and stores no token.
"""

from __future__ import annotations

import re
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from ..checks.runner import CheckOptions, open_course
from ..discovery.inventory import ROOT_MANIFEST, Course
from ..distribution.runner import ExportOptions, run_export
from ..models.result import Result
from .gh import Gh, Git, ToolError

_NAME = re.compile(r"^[A-Za-z0-9._-]+$")
SECRET = "STUDENT_REPO_TOKEN"


@dataclass(frozen=True)
class PublishOptions:
    root: Path | None = None
    owner: str | None = None
    author_repo: str | None = None  # default: <course-id>-source
    student_repo: str | None = None  # default: <course-id>
    student_private: bool = False
    dry_run: bool = False


class Refused(Exception):
    """Publishing would change something it must not."""


def _names(course: Course, options: PublishOptions, owner: str | None) -> tuple[str, str]:
    course_id = course.manifest.course.id
    author = options.author_repo or f"{course_id}-source"
    student = options.student_repo or course_id
    for name in (owner or "owner", author, student):
        if not _NAME.match(name):
            raise Refused(f"'{name}' is not a valid GitHub name")
    if author == student:
        raise Refused("the authoring and student repositories need different names")
    shown = owner or "<your gh account>"
    return f"{shown}/{author}", f"{shown}/{student}"


def record_student_repo(root: Path, repository: str) -> bool:
    """Set ``distribution.student_repo`` in ``course.yaml``. Returns whether it changed.

    Only that one line is written; the rest of the file stays as it is.
    """
    path = root / ROOT_MANIFEST
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if line.rstrip() == "distribution:"), None)
    entry = f"  student_repo: {repository}\n"
    if start is None:
        text = text.rstrip("\n") + f"\n\ndistribution:\n{entry}"
    else:
        end = start + 1
        while end < len(lines) and (lines[end].startswith((" ", "\t")) or not lines[end].strip()):
            end += 1
        block = lines[start + 1 : end]
        found = next(
            (i for i, line in enumerate(block) if line.strip().startswith("student_repo:")), None
        )
        if found is not None:
            current = block[found].split(":", 1)[1].strip().strip("'\"")
            if current == repository:
                return False
            if current:
                raise Refused(f"course.yaml already names {current} as the student repository")
            lines[start + 1 + found] = entry
        else:
            while block and not block[-1].strip():
                block.pop()
            lines.insert(start + 1 + len(block), entry)
        text = "".join(lines)
    path.write_text(text, encoding="utf-8")
    return True


def _plan(author: str, student: str, private: bool) -> list[str]:
    visibility = "private" if private else "public"
    return [
        f"check that {author} and {student} do not exist",
        f"set distribution.student_repo to {student} in course.yaml",
        "commit the course folder (git init first if needed)",
        f"create the private repository {author} from the course folder and push it",
        f"export the student files and create the {visibility} repository {student}",
        f"then create the {SECRET} secret in {author} for the delivery workflow",
    ]


def _publish(course: Course, options: PublishOptions, result: Result) -> None:
    root = course.root
    gh = None if options.dry_run else Gh()
    if gh is not None:
        gh.require_sign_in()
    owner = options.owner or (gh.login() if gh else None)
    author, student = _names(course, options, owner)
    data = {
        "author_repo": author,
        "student_repo": student,
        "dry_run": options.dry_run,
        "steps": _plan(author, student, options.student_private),
        "created": [],
        "secret": f"gh secret set {SECRET} --repo {author}",
    }
    result.data = data
    if gh is None:
        return
    for repository in (author, student):
        if gh.exists(repository):
            raise Refused(f"{repository} already exists; choose another name")
    git = Git(root)
    if git.is_repository():
        if "origin" in git.remotes():
            raise Refused("the course folder already has a remote named 'origin'")
        if git.has_commits() and not git.is_clean():
            raise Refused("the course folder has uncommitted changes; commit them first")
    preview = run_export(ExportOptions(root=root, kind="student", dry_run=True))
    if preview.exit_code:
        result.diagnostics.extend(preview.diagnostics)
        result.tooling, result.invalid = preview.tooling, preview.invalid
        return
    record_student_repo(root, student)
    if not git.is_repository():
        git.init()
    git.commit_all("Set up the course repository")
    gh.create(author, root, private=True)
    data["created"].append(author)
    with tempfile.TemporaryDirectory(prefix="course-student-") as temporary:
        folder = Path(temporary)
        synced = run_export(ExportOptions(root=root, kind="all", target=folder))
        if synced.exit_code:
            result.diagnostics.extend(synced.diagnostics)
            result.tooling = synced.tooling or synced.invalid or "the student export failed"
            return
        student_git = Git(folder)
        student_git.init()
        student_git.commit_all("Add the student materials")
        gh.create(student, folder, private=options.student_private)
    data["created"].append(student)


def run_publish(options: PublishOptions) -> Result:
    started = time.perf_counter()
    result = Result("publish")
    course = open_course(result, CheckOptions(root=options.root))
    if course is not None:
        try:
            _publish(course, options, result)
        except ToolError as error:
            result.tooling = str(error)
        except Refused as error:
            result.invalid = str(error)
    result.sort()
    result.duration_ms = round((time.perf_counter() - started) * 1000)
    return result
