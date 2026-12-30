"""Shared test helpers."""

import shutil
import stat
import sys
from pathlib import Path

import pytest

COURSES = Path(__file__).parent / "fixtures" / "courses"


@pytest.fixture
def fixture_copy(tmp_path):
    """Copy a fixture course into a temporary folder and return its path."""

    def copy(name: str) -> Path:
        target = tmp_path / name
        shutil.copytree(COURSES / name, target)
        return target

    return copy


FAKES = Path(__file__).parent / "fakes"


def install_fake_slidev(slides: Path) -> None:
    """Put the fake Slidev where a course's own Slidev would be."""
    bin_dir = slides / "node_modules" / ".bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(FAKES / "slidev.py", bin_dir / "fake_slidev.py")
    if sys.platform == "win32":
        launcher = bin_dir / "slidev.cmd"
        launcher.write_text(f'@"{sys.executable}" "%~dp0fake_slidev.py" %*\r\n', encoding="utf-8")
    else:
        launcher = bin_dir / "slidev"
        script = (bin_dir / "fake_slidev.py").read_text(encoding="utf-8")
        launcher.write_text(f"#!{sys.executable}\n{script}", encoding="utf-8")
        launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR)


@pytest.fixture
def fake_slidev():
    return install_fake_slidev


def install_fake(bin_dir: Path, name: str) -> None:
    """Put ``tests/fakes/<name>.py`` on ``bin_dir`` as a command called ``name``."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(FAKES / f"{name}.py", bin_dir / f"fake_{name}.py")
    if sys.platform == "win32":
        launcher = bin_dir / f"{name}.cmd"
        launcher.write_text(f'@"{sys.executable}" "%~dp0fake_{name}.py" %*\r\n', encoding="utf-8")
    else:
        launcher = bin_dir / name
        script = (bin_dir / f"fake_{name}.py").read_text(encoding="utf-8")
        launcher.write_text(f"#!{sys.executable}\n{script}", encoding="utf-8")
        launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR)
