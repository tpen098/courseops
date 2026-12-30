"""Value types shared by the manifest models: slugs, relative paths, text."""

from __future__ import annotations

import posixpath
import re
from pathlib import PurePosixPath
from typing import Annotated

from pydantic import AfterValidator

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_DRIVE = re.compile(r"^[A-Za-z]:")


def check_slug(value: str) -> str:
    """Accept lowercase words joined by single hyphens, such as ``control-flow``."""
    if not SLUG_PATTERN.match(value):
        raise ValueError(
            f"'{value}' is not a valid ID: use lowercase letters, digits and single "
            "hyphens, such as 'control-flow'"
        )
    return value


def check_relative(value: str) -> str:
    """Validate a manifest path lexically and return it normalized.

    The result uses ``/`` separators, has no ``.`` segments and keeps a
    trailing ``/`` when one was given. Raises :class:`ValueError` for empty,
    absolute, drive-qualified, backslashed or parent-climbing paths.
    """
    if not value or not value.strip():
        raise ValueError("path must not be empty")
    if "\\" in value:
        raise ValueError(f"use '/' in paths, not '\\': {value!r}")
    if value.startswith("/") or _DRIVE.match(value):
        raise ValueError(f"path must be relative: {value!r}")
    if ".." in PurePosixPath(value).parts:
        raise ValueError(f"path must not contain '..': {value!r}")
    normalized = posixpath.normpath(value)
    if normalized == ".":
        raise ValueError(f"path must name a file or folder: {value!r}")
    return normalized + "/" if value.endswith("/") else normalized


def _check_text(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be empty")
    return value


Slug = Annotated[str, AfterValidator(check_slug)]
RelPath = Annotated[str, AfterValidator(check_relative)]
Text = Annotated[str, AfterValidator(_check_text)]
