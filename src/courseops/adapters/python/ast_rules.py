"""Declarative AST rules: structural checks on a solution, never a substitute for tests.

A call rule is syntactic: it matches the name written at the call site, not
what that name refers to when the program runs.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from ...config.manifest import AstRule

_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


@dataclass(frozen=True)
class Violation:
    rule_index: int
    message: str


def _dotted(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return f"{base}.{node.attr}" if base else None
    return None


def _definitions(tree: ast.AST, prefix: str = "") -> Iterator[tuple[str, ast.AST]]:
    """Yield every function and class with its dotted name, such as ``Shape.area``."""
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, _DEFS):
            name = f"{prefix}{node.name}"
            yield name, node
            yield from _definitions(node, name + ".")
        else:
            yield from _definitions(node, prefix)


def _imports(nodes: Iterable[ast.AST]) -> set[str]:
    found = set()
    for node in nodes:
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            found.add(node.module)
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


def _calls(nodes: Iterable[ast.AST]) -> set[str]:
    return {name for n in nodes if isinstance(n, ast.Call) and (name := _dotted(n.func))}


def _holds(rule: AstRule, roots: list[ast.AST]) -> bool:
    nodes = [node for root in roots for node in ast.walk(root)]
    if rule.require is not None or rule.forbid is not None:
        kind = getattr(ast, rule.require or rule.forbid or "")
        present = any(isinstance(node, kind) for node in nodes)
        return present if rule.require is not None else not present
    if rule.require_def is not None:
        names = {name for root in roots for name, _ in _definitions(root)}
        return rule.require_def in names
    if rule.require_import is not None:
        wanted = rule.require_import
        return any(i == wanted or i.startswith(wanted + ".") for i in _imports(nodes))
    called = _calls(nodes)
    if rule.require_call is not None:
        return rule.require_call in called
    return rule.forbid_call not in called


def _describe(rule: AstRule) -> str:
    for key in ("require", "forbid", "require_def", "require_import", "require_call"):
        if getattr(rule, key) is not None:
            return f"{key}: {getattr(rule, key)}"
    return f"forbid_call: {rule.forbid_call}"


def check_rules(rules: list[AstRule], trees: dict[str, ast.Module]) -> list[Violation]:
    """Check each rule against the parsed files of one solution."""
    violations = []
    for index, rule in enumerate(rules):
        where = f" in '{rule.scope}'" if rule.scope else ""
        label = f"{_describe(rule)}{where}"
        roots: list[ast.AST] = list(trees.values())
        if rule.scope is not None:
            matches = [
                node
                for tree in trees.values()
                for name, node in _definitions(tree)
                if name == rule.scope
            ]
            if not matches:
                violations.append(
                    Violation(index, f"{label}: no function or class '{rule.scope}' to check")
                )
                continue
            if len(matches) > 1:
                violations.append(
                    Violation(
                        index,
                        f"{label}: '{rule.scope}' is defined {len(matches)} times, so the "
                        "rule is ambiguous",
                    )
                )
                continue
            roots = [matches[0]]
        if not _holds(rule, roots):
            violations.append(Violation(index, f"{rule.message} ({label})"))
    return violations
