"""Smoke tests for the package scaffold and console entry point."""

import importlib
import subprocess
import sys
from importlib.metadata import entry_points, version

import courseops

PACKAGE = courseops.__name__

COMPONENTS = [
    "cli",
    "config",
    "models",
    "discovery",
    "checks",
    "execution",
    "adapters",
    "adapters.python",
    "adapters.slidev",
    "storage",
    "distribution",
    "reporting",
    "scaffolding",
]


def test_version_matches_installed_metadata():
    assert courseops.__version__ == version(PACKAGE)


def test_component_packages_import():
    for name in COMPONENTS:
        importlib.import_module(f"{PACKAGE}.{name}")


def test_console_script_is_registered():
    scripts = {ep.name: ep.value for ep in entry_points(group="console_scripts")}
    assert scripts.get("course") == f"{PACKAGE}.cli:main"


def test_module_invocation_prints_version():
    result = subprocess.run(
        [sys.executable, "-m", PACKAGE, "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == courseops.__version__


def test_no_arguments_shows_help_without_error_trace():
    result = subprocess.run(
        [sys.executable, "-m", PACKAGE],
        capture_output=True,
        text=True,
        check=False,
    )
    assert "Usage" in result.stdout + result.stderr
    assert "Traceback" not in result.stderr
