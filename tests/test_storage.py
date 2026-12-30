"""Solution storage: one logical namespace, and archives that cannot escape staging."""

import hashlib
import zipfile

import pytest
from cli import COURSES

from courseops.storage.solutions import (
    ArchiveLimits,
    DirectorySolutions,
    StorageError,
    ZipSolutions,
    inspect_archive,
    open_solutions,
    storage_problems,
)

UNSAFE = COURSES / "unsafe-archives" / "modules"


def make_zip(path, entries):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return path


def test_canonical_archive_lookup_and_staging(tmp_path):
    store = open_solutions(COURSES / "zip-solutions" / "modules" / "introduction")
    assert isinstance(store, ZipSolutions)
    assert store.kind("solutions/rectangle_area.py") == "file"
    assert store.kind("solutions/helpers") == "dir"
    assert store.kind("solutions/missing.py") is None
    assert store.kind("exercises/rectangle_area.py") is None
    staged = store.stage("solutions/rectangle_area.py", tmp_path / "candidate.py")
    assert "width * height" in staged.read_text()


def test_folder_solution_in_an_archive(tmp_path):
    archive = make_zip(
        tmp_path / "solution.zip",
        [("app/main.py", "print(1)\n"), ("app/pkg/__init__.py", ""), ("other.py", "")],
    )
    store = ZipSolutions(archive)
    assert store.kind("solutions/app/") == "dir"
    store.stage("solutions/app/", tmp_path / "out")
    staged = sorted(
        p.relative_to(tmp_path / "out").as_posix() for p in (tmp_path / "out").rglob("*")
    )
    assert staged == ["main.py", "pkg", "pkg/__init__.py"]


def test_directory_store_stages_files_and_folders(tmp_path):
    module = tmp_path / "module"
    (module / "solutions" / "app").mkdir(parents=True)
    (module / "solutions" / "app" / "main.py").write_text("x = 1\n")
    (module / "solutions" / "one.py").write_text("y = 2\n")
    store = open_solutions(module)
    assert isinstance(store, DirectorySolutions)
    assert store.stage("solutions/one.py", tmp_path / "a" / "one.py").read_text() == "y = 2\n"
    store.stage("solutions/app/", tmp_path / "b")
    assert (tmp_path / "b" / "main.py").is_file()


@pytest.mark.parametrize(
    ("module", "message"),
    [
        ("traversal", "leaves the archive"),
        ("absolute", "absolute"),
        ("duplicate", "more than once"),
        ("symlink", "symbolic link"),
        ("expansion", "expands more than 100 times"),
    ],
)
def test_unsafe_archives_are_refused_before_anything_is_written(tmp_path, module, message):
    archive = UNSAFE / module / "solution.zip"
    before = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert any(message in problem for problem in inspect_archive(archive))
    with pytest.raises(StorageError, match=message):
        open_solutions(UNSAFE / module)
    assert list(tmp_path.iterdir()) == []
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == before


def test_wrapper_folder_and_both_formats():
    assert any(
        "extra 'solution/' folder" in p
        for p in storage_problems(COURSES / "solution-storage" / "modules" / "wrapped")
    )
    assert storage_problems(COURSES / "solution-storage" / "modules" / "both") == [
        "has both a solutions/ folder and a solution.zip; keep only one"
    ]


def test_names_that_differ_only_in_case_collide(tmp_path):
    archive = make_zip(tmp_path / "s.zip", [("Area.py", ""), ("area.py", "")])
    assert inspect_archive(archive) == ["entry 'area.py' appears more than once"]


def test_count_size_and_total_limits(tmp_path):
    archive = make_zip(tmp_path / "s.zip", [(f"f{i}.py", "x" * 50) for i in range(5)])
    limits = ArchiveLimits(entries=3, entry_bytes=40, total_bytes=100)
    problems = inspect_archive(archive, limits)
    assert "has 5 entries, more than 3" in problems
    assert "entry 'f0.py' expands to more than 40 bytes" in problems
    assert "expands to 250 bytes, more than 100" in problems


def test_not_a_zip(tmp_path):
    archive = tmp_path / "solution.zip"
    archive.write_bytes(b"not a zip")
    assert inspect_archive(archive)[0].startswith("cannot be read as a ZIP archive")


def test_entry_that_lies_about_its_size_is_stopped(tmp_path):
    archive = make_zip(tmp_path / "s.zip", [("big.py", "x" * 10_000)])
    store = ZipSolutions(archive)
    store._files["big.py"].file_size = 10  # what a crafted header could claim
    with pytest.raises(StorageError, match=r"big\.py"):
        store.stage("solutions/big.py", tmp_path / "out" / "big.py")
    assert not (tmp_path / "out" / "big.py").exists()


def test_staging_never_overwrites(tmp_path):
    store = ZipSolutions(make_zip(tmp_path / "s.zip", [("a.py", "new")]))
    target = tmp_path / "a.py"
    target.write_text("old")
    with pytest.raises(StorageError):
        store.stage("solutions/a.py", target)
    assert target.read_text() == "old"
