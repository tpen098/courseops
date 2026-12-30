"""Which files changed since a Git ref, for ``course check --changed``.

This asks Git for file names only. It never runs course code.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class ChangesError(Exception):
    """Git could not answer. ``tooling`` is True when Git itself is missing."""

    def __init__(self, message: str, tooling: bool = False) -> None:
        super().__init__(message)
        self.tooling = tooling


def _git(root: Path, *args: str) -> str:
    git = shutil.which("git")
    if git is None:
        raise ChangesError("git is not installed or not on PATH", tooling=True)
    result = subprocess.run(
        [git, *args], cwd=root, capture_output=True, text=True, encoding="utf-8", check=False
    )
    if result.returncode != 0:
        detail = result.stderr.strip().splitlines()
        raise ChangesError(detail[-1] if detail else f"git {args[0]} failed")
    return result.stdout


def default_base(root: Path) -> str:
    """Return the merge base of HEAD with the default branch."""
    candidates = []
    try:
        candidates.append(_git(root, "rev-parse", "--abbrev-ref", "origin/HEAD").strip())
    except ChangesError as error:
        if error.tooling:
            raise
    candidates += ["origin/main", "origin/master", "main", "master"]
    for branch in candidates:
        try:
            return _git(root, "merge-base", "HEAD", branch).strip()
        except ChangesError as error:
            if error.tooling:
                raise
    raise ChangesError("cannot find the default branch; pass a ref, such as --changed main")


def changed_files(root: Path, ref: str | None = None) -> set[str]:
    """Return course-relative paths changed since ``ref``, including untracked files."""
    try:
        _git(root, "rev-parse", "--is-inside-work-tree")
    except ChangesError as error:
        if error.tooling:
            raise
        raise ChangesError(f"{root} is not inside a Git repository") from None
    base = ref or default_base(root)
    try:
        _git(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
    except ChangesError:
        raise ChangesError(f"unknown Git ref '{base}'") from None
    tracked = _git(root, "diff", "--name-only", "--relative", base, "--")
    untracked = _git(root, "ls-files", "--others", "--exclude-standard")
    return {line for line in (tracked + untracked).splitlines() if line}
