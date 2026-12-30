"""The only place the toolkit calls ``gh`` or changes Git state for publishing.

``gh`` and ``git`` are the owner's own tools, so they run with the owner's
environment: that is how ``gh`` finds its sign-in. Nothing here stores a token.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

TIMEOUT = 300


class ToolError(Exception):
    """``gh`` or ``git`` is missing, signed out or failed."""


@dataclass(frozen=True)
class Completed:
    returncode: int
    stdout: str
    stderr: str


def _run(argv: Sequence[str], cwd: Path | None = None) -> Completed:
    try:
        done = subprocess.run(
            list(argv),
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ToolError(f"cannot run {Path(argv[0]).name}: {error}") from None
    return Completed(done.returncode, done.stdout, done.stderr)


def _explain(done: Completed) -> str:
    return (done.stderr.strip() or done.stdout.strip() or f"exit code {done.returncode}")[-500:]


class Gh:
    """Thin wrapper around the ``gh`` command."""

    def __init__(self) -> None:
        found = shutil.which("gh")
        if found is None:
            raise ToolError("the GitHub CLI 'gh' is not installed; see https://cli.github.com")
        self.command = found

    def run(self, *args: str, cwd: Path | None = None) -> Completed:
        return _run([self.command, *args], cwd)

    def require_sign_in(self) -> None:
        if self.run("auth", "status").returncode != 0:
            raise ToolError("'gh' is not signed in; run 'gh auth login' first")

    def login(self) -> str:
        done = self.run("api", "user", "--jq", ".login")
        if done.returncode != 0 or not done.stdout.strip():
            raise ToolError(f"cannot read the signed-in GitHub account: {_explain(done)}")
        return done.stdout.strip()

    def exists(self, repository: str) -> bool:
        return self.run("repo", "view", repository, "--json", "name").returncode == 0

    def create(self, repository: str, source: Path, private: bool) -> None:
        visibility = "--private" if private else "--public"
        done = self.run("repo", "create", repository, visibility, "--source", str(source), "--push")
        if done.returncode != 0:
            raise ToolError(f"gh could not create {repository}: {_explain(done)}")


class Git:
    """The few Git steps publishing needs, in one folder."""

    def __init__(self, folder: Path) -> None:
        found = shutil.which("git")
        if found is None:
            raise ToolError("'git' is not installed")
        self.command = found
        self.folder = folder

    def run(self, *args: str) -> Completed:
        done = _run([self.command, *args], self.folder)
        if done.returncode != 0:
            raise ToolError(f"git {args[0]} failed in {self.folder}: {_explain(done)}")
        return done

    def is_repository(self) -> bool:
        return (self.folder / ".git").exists()

    def has_commits(self) -> bool:
        return _run([self.command, "rev-parse", "--verify", "HEAD"], self.folder).returncode == 0

    def is_clean(self) -> bool:
        return not self.run("status", "--porcelain").stdout.strip()

    def remotes(self) -> list[str]:
        return self.run("remote").stdout.split()

    def commit_all(self, message: str) -> None:
        self.run("add", "-A")
        if _run([self.command, "diff", "--cached", "--quiet"], self.folder).returncode != 0:
            self.run("commit", "-q", "-m", message)

    def init(self) -> None:
        self.run("init", "-q", "-b", "main")
