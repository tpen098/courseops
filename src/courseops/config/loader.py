"""Safe YAML loading that rejects duplicate keys and remembers where each key is."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from yaml.constructor import ConstructorError, SafeConstructor
from yaml.nodes import MappingNode, Node, SequenceNode

Location = tuple[str | int, ...]


@dataclass(frozen=True)
class ConfigIssue:
    """One problem found while loading or validating a manifest."""

    file: str
    message: str
    line: int | None = None
    location: str = ""


class ConfigError(Exception):
    """Raised when a manifest cannot be loaded or validated."""

    def __init__(self, issues: list[ConfigIssue] | tuple[ConfigIssue, ...]) -> None:
        self.issues = tuple(issues)
        super().__init__("; ".join(issue.message for issue in self.issues))


class _DuplicateKey(Exception):
    def __init__(self, key: object, line: int, first_line: int) -> None:
        self.key = key
        self.line = line
        self.first_line = first_line


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe loader whose mappings refuse repeated keys."""

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[Any, Any]:
        self.flatten_mapping(node)
        seen: dict[object, int] = {}
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            line = key_node.start_mark.line + 1
            try:
                first = seen.get(key)
            except TypeError:
                raise ConstructorError(
                    None, None, "found an unhashable key", key_node.start_mark
                ) from None
            if first is not None:
                raise _DuplicateKey(key, line, first)
            seen[key] = line
        return SafeConstructor.construct_mapping(self, node, deep=deep)


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    lambda loader, node: loader.construct_mapping(node),
)


@dataclass(frozen=True)
class LoadedYaml:
    """Parsed YAML data and the line of every key and list item."""

    data: Any
    lines: dict[Location, int]

    def line_for(self, location: Location) -> int | None:
        """Return the line of the deepest known part of ``location``."""
        for end in range(len(location), 0, -1):
            line = self.lines.get(tuple(location[:end]))
            if line is not None:
                return line
        return None


def _record_lines(node: Node | None, prefix: Location, lines: dict[Location, int]) -> None:
    if isinstance(node, MappingNode):
        for key_node, value_node in node.value:
            key = key_node.value if isinstance(key_node.value, str) else str(key_node.value)
            location = (*prefix, key)
            lines[location] = key_node.start_mark.line + 1
            _record_lines(value_node, location, lines)
    elif isinstance(node, SequenceNode):
        for index, item in enumerate(node.value):
            location = (*prefix, index)
            lines[location] = item.start_mark.line + 1
            _record_lines(item, location, lines)


def load_yaml(path: Path, display: str) -> LoadedYaml:
    """Load one YAML document safely.

    ``display`` is the root-relative name used in issues. Raises
    :class:`ConfigError` for unreadable files, YAML syntax errors, duplicate
    keys and empty documents.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigError([ConfigIssue(display, f"cannot read file: {error}")]) from None

    loader = _UniqueKeyLoader(text)
    try:
        node = loader.get_single_node()
        data = loader.construct_document(node) if node is not None else None
    except _DuplicateKey as duplicate:
        message = f"duplicate key '{duplicate.key}' (first defined on line {duplicate.first_line})"
        raise ConfigError([ConfigIssue(display, message, duplicate.line)]) from None
    except yaml.MarkedYAMLError as error:
        line = error.problem_mark.line + 1 if error.problem_mark else None
        problem = error.problem or str(error)
        raise ConfigError([ConfigIssue(display, f"invalid YAML: {problem}", line)]) from None
    except yaml.YAMLError as error:
        raise ConfigError([ConfigIssue(display, f"invalid YAML: {error}")]) from None
    finally:
        loader.dispose()

    if data is None:
        raise ConfigError([ConfigIssue(display, "file is empty")])

    lines: dict[Location, int] = {}
    _record_lines(node, (), lines)
    return LoadedYaml(data, lines)
