"""Enforce the dependency rules between the package's components."""

import ast
from pathlib import Path

import pytest

import courseops

SOURCE = Path(courseops.__file__).parent


def internal_imports(path: Path) -> set[str]:
    """Return the top-level components a module imports from the package."""
    package_parts = path.relative_to(SOURCE).parent.parts
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            if node.level == 0:
                parts = (node.module or "").split(".")
                if parts[0] == courseops.__name__ and len(parts) > 1:
                    found.add(parts[1])
            else:
                base = package_parts[: len(package_parts) - node.level + 1]
                parts = [*base, *(node.module or "").split(".")]
                parts = [p for p in parts if p]
                if parts:
                    found.add(parts[0])
                elif node.names:
                    found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] == courseops.__name__ and len(parts) > 1:
                    found.add(parts[1])
    return found


MODULES = sorted(
    p
    for p in SOURCE.rglob("*.py")
    if len(p.relative_to(SOURCE).parts) > 1 and p.relative_to(SOURCE).parts[0] != "cli"
)


@pytest.mark.parametrize("path", MODULES, ids=lambda p: p.relative_to(SOURCE).as_posix())
def test_dependency_rules(path):
    component = path.relative_to(SOURCE).parts[0].removesuffix(".py")
    imports = internal_imports(path) - {component}
    assert "cli" not in imports
    if component == "models":
        assert not imports, imports
    if component == "checks":
        assert "execution" not in imports


def test_only_publishing_runs_gh():
    for path in SOURCE.rglob("*.py"):
        component = path.relative_to(SOURCE).parts[0]
        if component not in ("publishing", "scaffolding"):  # scaffolding only writes workflow text
            assert 'which("gh")' not in path.read_text(encoding="utf-8"), path
