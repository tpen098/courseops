"""Load a manifest file and validate it against its model, collecting every issue."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from .loader import ConfigError, ConfigIssue, LoadedYaml, load_yaml
from .manifest import SCHEMA_VERSION, CourseManifest, ModuleManifest


def _dotted(location: tuple[str | int, ...]) -> str:
    text = ""
    for part in location:
        text += f"[{part}]" if isinstance(part, int) else (f".{part}" if text else str(part))
    return text


def _message(error: dict[str, Any]) -> str:
    message = str(error["msg"])
    for prefix in ("Value error, ", "Assertion failed, "):
        if message.startswith(prefix):
            message = message[len(prefix) :]
    if error["type"] == "extra_forbidden":
        message = "unknown key"
    elif error["type"] == "missing":
        message = "required key is missing"
    return message


def _validate[M: BaseModel](model: type[M], loaded: LoadedYaml, display: str) -> M:
    if not isinstance(loaded.data, dict):
        raise ConfigError([ConfigIssue(display, "top level must be a mapping of keys", 1)])
    try:
        return model.model_validate(loaded.data)
    except ValidationError as error:
        issues = []
        for item in error.errors(include_url=False):
            location = tuple(item["loc"])
            # Unions report one branch per type; keep the location readable.
            location = tuple(part for part in location if not str(part).endswith("]"))
            issues.append(
                ConfigIssue(
                    display,
                    _message(item),
                    loaded.line_for(location),
                    _dotted(location),
                )
            )
        raise ConfigError(issues) from None


def load_course_manifest(path: Path, display: str = "course.yaml") -> CourseManifest:
    """Load and validate a root manifest. Raises :class:`ConfigError`."""
    return read_course_manifest(path, display)[0]


def load_module_manifest(path: Path, display: str) -> ModuleManifest:
    """Load and validate a module manifest. Raises :class:`ConfigError`."""
    return read_module_manifest(path, display)[0]


def read_course_manifest(
    path: Path, display: str = "course.yaml"
) -> tuple[CourseManifest, LoadedYaml]:
    """Like :func:`load_course_manifest`, also returning key line numbers."""
    loaded = load_yaml(path, display)
    if isinstance(loaded.data, dict) and "version" in loaded.data:
        version = loaded.data["version"]
        if version != SCHEMA_VERSION or isinstance(version, bool):
            message = (
                f"unsupported schema version {version!r}; this toolkit reads version "
                f"{SCHEMA_VERSION}"
            )
            raise ConfigError(
                [ConfigIssue(display, message, loaded.line_for(("version",)), "version")]
            )
    return _validate(CourseManifest, loaded, display), loaded


def read_module_manifest(path: Path, display: str) -> tuple[ModuleManifest, LoadedYaml]:
    """Like :func:`load_module_manifest`, also returning key line numbers."""
    loaded = load_yaml(path, display)
    return _validate(ModuleManifest, loaded, display), loaded
