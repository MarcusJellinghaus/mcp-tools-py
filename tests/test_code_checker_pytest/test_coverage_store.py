"""Tests for the saved coverage store."""

import hashlib
import json
import os
import re
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from mcp_tools_py.code_checker_pytest.coverage_store import (
    METADATA_FILE,
    STORE_DIR,
    STORE_VERSION,
    clear_saved,
    finish_coverage_run,
    freshness_roots,
    hash_python_files,
    load_saved,
    start_coverage_run,
    view_of_runs,
    write_saved,
)
from mcp_tools_py.code_checker_pytest.models import PytestReport, Summary
from mcp_tools_py.code_checker_pytest.verdict import RunStatus
from tests.test_code_checker_pytest._coverage_report import (
    _coverage_run,
    _file,
    _metadata,
    _report,
    _run,
    _saved,
    _verdict,
    _write_metadata,
    _write_source,
)


def _make_dirs(project: Path, *names: str) -> None:
    """Create directories below the project."""
    for name in names:
        (project / name).mkdir(parents=True)


def _write_layout(project: Path, where: str, testpaths: str) -> None:
    """Write a pyproject.toml naming the source and test directories."""
    (project / "pyproject.toml").write_text(
        f"[tool.setuptools.packages.find]\nwhere = {where}\n\n"
        f"[tool.pytest.ini_options]\ntestpaths = {testpaths}\n",
        encoding="utf-8",
    )


def _metadata_without(key: str) -> bytes:
    """The content of a metadata file lacking one top-level key."""
    document = {"version": STORE_VERSION, **_saved()}
    del document[key]
    return json.dumps(document).encode()


def _run_without(key: str) -> dict[str, Any]:
    """A run entry lacking one key."""
    run = _run()
    del run[key]
    return run


class TestFreshnessRoots:
    """Test which directories decide whether saved data is still fresh."""

    def test_collects_all_kinds_of_directories(self, tmp_path: Path) -> None:
        """Source, explicit, test directories and test_folder are all roots."""
        _write_layout(tmp_path, '["src"]', '["tests", "integration"]')
        _make_dirs(tmp_path, "src", "lib", "tests", "integration", "extra")

        assert freshness_roots(str(tmp_path), ["lib"], "extra") == [
            "src",
            "lib",
            "tests",
            "integration",
            "extra",
        ]

    def test_package_name_in_coverage_source_is_skipped(self, tmp_path: Path) -> None:
        """A coverage_source entry that is no directory adds no root."""
        _write_layout(tmp_path, '["src"]', '["tests"]')
        _make_dirs(tmp_path, "src", "tests")

        assert freshness_roots(str(tmp_path), ["mypkg"], "tests") == ["src", "tests"]

    def test_flat_layout_does_not_include_the_project(self, tmp_path: Path) -> None:
        """where = ["."] gives no source root and doesn't raise."""
        _write_layout(tmp_path, '["."]', '["tests"]')
        _make_dirs(tmp_path, "lib", "tests")

        assert freshness_roots(str(tmp_path), ["lib"], "tests") == ["lib", "tests"]

    def test_invalid_pyproject_keeps_the_arguments(self, tmp_path: Path) -> None:
        """Invalid TOML costs the configured roots, without raising."""
        (tmp_path / "pyproject.toml").write_text("invalid {{{{", encoding="utf-8")
        _make_dirs(tmp_path, "src", "lib", "checks")

        assert freshness_roots(str(tmp_path), ["lib"], "checks") == ["lib", "checks"]

    def test_dedupes_by_normalized_path(self, tmp_path: Path) -> None:
        """Spellings of one directory give one normalized root."""
        _write_layout(tmp_path, '["src"]', '["tests"]')
        _make_dirs(tmp_path, "src", "tests")

        assert freshness_roots(str(tmp_path), ["./src", "src/"], "tests/") == [
            "src",
            "tests",
        ]

    def test_missing_directories_are_dropped(self, tmp_path: Path) -> None:
        """Nothing that isn't on disk is a root."""
        _write_layout(tmp_path, '["src"]', '["tests"]')

        assert not freshness_roots(str(tmp_path), None, "tests")

    def test_none_with_empty_testpaths_uses_tests(self, tmp_path: Path) -> None:
        """test_folder=None and testpaths = [] fall back to tests."""
        _write_layout(tmp_path, '["src"]', "[]")
        _make_dirs(tmp_path, "src", "tests")

        assert "tests" in freshness_roots(str(tmp_path), None, None)

    def test_none_with_missing_testpaths_uses_tests(self, tmp_path: Path) -> None:
        """test_folder=None and no testpaths entry on disk fall back to tests."""
        _write_layout(tmp_path, '["src"]', '["nope"]')
        _make_dirs(tmp_path, "src", "tests")

        assert "tests" in freshness_roots(str(tmp_path), None, None)

    def test_none_expands_testpaths_globs(self, tmp_path: Path) -> None:
        """test_folder=None makes each folder a testpaths glob matches a root."""
        _write_layout(tmp_path, '["src"]', '["pkgs/*/tests"]')
        _make_dirs(tmp_path, "src", "pkgs/a/tests")

        assert "pkgs/a/tests" in freshness_roots(str(tmp_path), None, None)

    def test_none_with_invalid_pyproject_does_not_raise(self, tmp_path: Path) -> None:
        """test_folder=None and invalid TOML give roots without raising."""
        (tmp_path / "pyproject.toml").write_text("invalid {{{{", encoding="utf-8")
        _make_dirs(tmp_path, "lib")

        assert freshness_roots(str(tmp_path), ["lib"], None) == ["lib"]

    @pytest.mark.parametrize("test_folder", [None, "checks"])
    def test_unreadable_pytest_config_does_not_raise(
        self, tmp_path: Path, test_folder: str | None
    ) -> None:
        """An OSError reading the pytest config gives roots without raising."""
        (tmp_path / "tox.ini").write_text("[pytest]\n", encoding="utf-8")
        _make_dirs(tmp_path, "lib", "checks")

        with patch(
            "mcp_tools_py.utils.pytest_config_file.read_file",
            side_effect=OSError("denied"),
        ):
            roots = freshness_roots(str(tmp_path), ["lib"], test_folder)

        assert roots == ["lib", *([test_folder] if test_folder else [])]


class TestHashPythonFiles:
    """Test the mapping of Python files to digests."""

    def test_keys_are_posix_relative_paths(self, tmp_path: Path) -> None:
        """Keys use forward slashes and values are SHA-256 of the bytes."""
        (tmp_path / "src" / "pkg").mkdir(parents=True)
        (tmp_path / "src" / "pkg" / "a.py").write_bytes(b"x = 1\n")

        assert hash_python_files(str(tmp_path), ["src"]) == {
            "src/pkg/a.py": hashlib.sha256(b"x = 1\n").hexdigest()
        }

    def test_prunes_environments_hidden_and_cache_directories(
        self, tmp_path: Path
    ) -> None:
        """Only regular source directories are walked."""
        _write_source(tmp_path, "src/keep.py")
        _write_source(tmp_path, "src/.venv/pyvenv.cfg", "home = x\n")
        _write_source(tmp_path, "src/.venv/skip.py")
        _write_source(tmp_path, "src/env/pyvenv.cfg", "home = x\n")
        _write_source(tmp_path, "src/env/skip.py")
        _write_source(tmp_path, "src/.hidden/skip.py")
        _write_source(tmp_path, "src/__pycache__/skip.py")

        assert list(hash_python_files(str(tmp_path), ["src"])) == ["src/keep.py"]

    def test_ignores_other_file_types(self, tmp_path: Path) -> None:
        """Only .py files are hashed."""
        _write_source(tmp_path, "src/a.py")
        _write_source(tmp_path, "src/data.txt")
        _write_source(tmp_path, "src/b.pyc")

        assert list(hash_python_files(str(tmp_path), ["src"])) == ["src/a.py"]

    def test_edit_add_and_delete_change_the_mapping(self, tmp_path: Path) -> None:
        """Each kind of change gives a different mapping."""
        source = _write_source(tmp_path, "src/a.py")
        original = hash_python_files(str(tmp_path), ["src"])
        assert hash_python_files(str(tmp_path), ["src"]) == original

        source.write_text("x = 2\n", encoding="utf-8")
        edited = hash_python_files(str(tmp_path), ["src"])
        assert edited != original

        added = _write_source(tmp_path, "src/b.py")
        assert hash_python_files(str(tmp_path), ["src"]) != edited

        added.unlink()
        assert hash_python_files(str(tmp_path), ["src"]) == edited
        source.unlink()
        assert not hash_python_files(str(tmp_path), ["src"])

    def test_unreadable_file_is_stored_as_such(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An OSError on one file doesn't raise."""
        _write_source(tmp_path, "src/a.py")

        def refuse(*_args: Any, **_kwargs: Any) -> None:
            raise OSError("denied")

        monkeypatch.setattr(hashlib, "file_digest", refuse)

        assert hash_python_files(str(tmp_path), ["src"]) == {"src/a.py": "unreadable"}

    def test_root_on_another_drive_keeps_its_own_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A file with no relative path to the project doesn't raise."""
        source = _write_source(tmp_path, "src/a.py")

        def no_relative_path(*_args: Any, **_kwargs: Any) -> str:
            raise ValueError("path is on mount 'D:'")

        monkeypatch.setattr(os.path, "relpath", no_relative_path)

        assert list(hash_python_files(str(tmp_path), ["src"])) == [source.as_posix()]


class TestWriteAndLoad:
    """Test saving and reading the metadata."""

    def test_round_trip(self, tmp_path: Path) -> None:
        """What was written is what load_saved returns, with the version."""
        saved = _saved()

        write_saved(str(tmp_path), saved, None)

        loaded = load_saved(str(tmp_path))
        assert loaded == {**_saved(), "version": STORE_VERSION}
        assert loaded == saved

    def test_file_is_compact(self, tmp_path: Path) -> None:
        """A report read from a pretty-printed file is stored on one line."""
        pretty = json.dumps({"files": {"src/a.py": {"lines": [1, 2]}}}, indent=4)

        write_saved(str(tmp_path), _saved(report=json.loads(pretty)), None)

        content = (tmp_path / STORE_DIR / METADATA_FILE).read_bytes()
        assert b"\n" not in content
        assert b'": ' not in content

    def test_gitignore_is_written_and_recreated(self, tmp_path: Path) -> None:
        """The store ignores itself, also after the file was deleted."""
        gitignore = tmp_path / STORE_DIR / ".gitignore"

        write_saved(str(tmp_path), _saved(), None)
        assert gitignore.read_text(encoding="utf-8").strip() == "*"

        gitignore.unlink()
        write_saved(str(tmp_path), _saved(), None)
        assert gitignore.read_text(encoding="utf-8").strip() == "*"

    def test_missing_data_file_is_tolerated(self, tmp_path: Path) -> None:
        """A data file that doesn't exist leaves data_file None."""
        saved = _saved(runs=[_run(data_file="stale")])

        write_saved(str(tmp_path), saved, str(tmp_path / "nothing.coverage"))

        loaded = load_saved(str(tmp_path))
        assert loaded is not None
        assert loaded["runs"][-1]["data_file"] is None

    def test_data_file_is_copied_under_a_unique_name(self, tmp_path: Path) -> None:
        """The newest run references a copy, and each save gets a new name."""
        data_file = tmp_path / ".coverage"
        data_file.write_bytes(b"data")
        first = _saved()
        second = _saved()

        write_saved(str(tmp_path), first, str(data_file))
        write_saved(str(tmp_path), second, str(data_file))

        first_name = first["runs"][-1]["data_file"]
        second_name = second["runs"][-1]["data_file"]
        assert re.fullmatch(r"run-[0-9a-f-]{36}\.coverage", second_name)
        assert first_name != second_name
        assert (tmp_path / STORE_DIR / second_name).read_bytes() == b"data"
        assert data_file.exists()

    def test_only_unreferenced_data_files_are_deleted(self, tmp_path: Path) -> None:
        """Cleanup after the replace keeps what the runs reference."""
        data_file = tmp_path / ".coverage"
        data_file.write_bytes(b"data")
        store = tmp_path / STORE_DIR
        store.mkdir(parents=True)
        (store / "run-kept.coverage").write_bytes(b"kept")
        (store / "run-orphan.coverage").write_bytes(b"orphan")
        saved = _saved(runs=[_run(data_file="run-kept.coverage"), _run()])

        write_saved(str(tmp_path), saved, str(data_file))

        assert sorted(path.name for path in store.glob("run-*.coverage")) == sorted(
            ["run-kept.coverage", saved["runs"][-1]["data_file"]]
        )

    def test_failed_replace_removes_the_temp_file_and_propagates(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The previous metadata survives, and no temp file stays behind."""
        write_saved(str(tmp_path), _saved(fail_under=1.0), None)
        store = tmp_path / STORE_DIR
        before = sorted(path.name for path in store.iterdir())

        def refuse(*_args: Any, **_kwargs: Any) -> None:
            raise OSError("locked")

        monkeypatch.setattr(os, "replace", refuse)

        with pytest.raises(OSError, match="locked"):
            write_saved(str(tmp_path), _saved(fail_under=2.0), None)

        assert sorted(path.name for path in store.iterdir()) == before
        loaded = load_saved(str(tmp_path))
        assert loaded is not None
        assert loaded["fail_under"] == 1.0

    def test_no_file_loads_as_none(self, tmp_path: Path) -> None:
        """A project that never saved has no saved data."""
        assert load_saved(str(tmp_path)) is None

    @pytest.mark.parametrize(
        "content",
        [
            pytest.param(b"{not json", id="corrupt-json"),
            pytest.param(b"\xff\xfe\x00", id="not-utf8"),
            pytest.param(b"[1, 2]", id="json-list"),
            pytest.param(_metadata(version=STORE_VERSION + 1), id="wrong-version"),
            pytest.param(_metadata_without("version"), id="no-version"),
            pytest.param(_metadata_without("report"), id="no-report"),
            pytest.param(_metadata_without("hashes"), id="no-hashes"),
            pytest.param(_metadata_without("roots"), id="no-roots"),
            pytest.param(_metadata_without("sources"), id="no-sources"),
            pytest.param(_metadata_without("fail_under"), id="no-fail-under"),
            pytest.param(_metadata_without("runs"), id="no-runs"),
            pytest.param(_metadata(report=[]), id="report-not-dict"),
            pytest.param(_metadata(report={}), id="report-no-files"),
            pytest.param(_metadata(report={"files": []}), id="files-not-dict"),
            pytest.param(_metadata(hashes=[]), id="hashes-not-dict"),
            pytest.param(_metadata(roots={}), id="roots-not-list"),
            pytest.param(_metadata(sources="src"), id="sources-not-list"),
            pytest.param(_metadata(runs={}), id="runs-not-list"),
            pytest.param(_metadata(runs=["run"]), id="run-not-dict"),
            *(
                pytest.param(_metadata(runs=[_run_without(key)]), id=f"run-no-{key}")
                for key in _run()
            ),
        ],
    )
    def test_invalid_metadata_loads_as_none(
        self, tmp_path: Path, content: bytes
    ) -> None:
        """Anything but the expected structure counts as no saved data."""
        _write_metadata(tmp_path, content)

        assert load_saved(str(tmp_path)) is None


class TestClearSaved:
    """Test removing the saved data."""

    def test_removes_the_data(self, tmp_path: Path) -> None:
        """The whole store directory goes."""
        data_file = tmp_path / ".coverage"
        data_file.write_bytes(b"data")
        write_saved(str(tmp_path), _saved(), str(data_file))

        clear_saved(str(tmp_path))

        assert load_saved(str(tmp_path)) is None
        assert not (tmp_path / STORE_DIR).exists()

    def test_creates_nothing_without_a_store(self, tmp_path: Path) -> None:
        """A project with no store stays as it was."""
        clear_saved(str(tmp_path))

        assert not os.listdir(tmp_path)

    def test_oserror_propagates(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The caller decides what a failed clear means."""
        write_saved(str(tmp_path), _saved(), None)

        def refuse(*_args: Any, **_kwargs: Any) -> None:
            raise OSError("locked")

        monkeypatch.setattr(shutil, "rmtree", refuse)

        with pytest.raises(OSError, match="locked"):
            clear_saved(str(tmp_path))


class TestStartCoverageRun:
    """Test what is recorded before pytest starts."""

    def test_records_the_project_state(self, tmp_path: Path) -> None:
        """Sources are normalized and sorted; hashes cover the roots."""
        _write_layout(tmp_path, '["src"]', '["tests"]')
        _write_source(tmp_path, "src/a.py")
        _write_source(tmp_path, "tests/test_a.py")

        run = start_coverage_run(
            str(tmp_path),
            "temp",
            "tests",
            None,
            ["./src", "lib\\sub"],
            1.0,
            "selection: x",
            "identity",
            "python",
            {"A": "1"},
            30,
        )

        assert run.sources == ["lib/sub", "src"]
        assert run.roots == ["src", "tests"]
        assert list(run.hashes) == ["src/a.py", "tests/test_a.py"]
        assert run.fail_under == 1.0
        assert run.selection == "selection: x"
        assert run.identity == "identity"
        assert run.interpreter == "python"
        assert run.env_vars == {"A": "1"}
        assert run.timeout_seconds == 30
        assert run.combine is False

    def test_raw_coverage_source_adds_a_root(self, tmp_path: Path) -> None:
        """The roots use the caller's coverage_source, not the sources."""
        _write_layout(tmp_path, '["src"]', '["tests"]')
        _make_dirs(tmp_path, "src", "tests", "lib", "other")

        run = start_coverage_run(
            str(tmp_path),
            "temp",
            "tests",
            ["lib"],
            ["other"],
            None,
            "selection: x",
            "identity",
            "python",
            None,
            30,
        )

        assert run.roots == ["src", "lib", "tests"]


class TestFinishCoverageRun:
    """Test saving or clearing the data of a finished run."""

    def test_data_is_saved_with_the_run_state(self, tmp_path: Path) -> None:
        """The metadata holds the report, the start state and the data file."""
        project = tmp_path / "project"
        temp_dir = tmp_path / "temp"
        temp_dir.mkdir()
        (temp_dir / ".coverage").write_bytes(b"data")
        run = _coverage_run(project, temp_dir)
        data: dict[str, Any] = {"files": {"src/a.py": {}}}

        finished = finish_coverage_run(run, data, None, _verdict())

        saved = load_saved(str(project))
        assert saved is not None
        assert saved["report"] == data
        assert saved["hashes"] == run.hashes
        assert saved["roots"] == run.roots
        assert saved["sources"] == ["src"]
        assert saved["fail_under"] == 0.0
        entry = saved["runs"][0]
        assert entry["identity"] == "identity-new"
        assert entry["selection"] == "selection: markers 'x'"
        assert (project / STORE_DIR / entry["data_file"]).read_bytes() == b"data"
        assert finished.data == data
        assert finished.selection == "selection: markers 'x'"
        assert not finished.notes

    def test_outcome_is_stored_and_returned(self, tmp_path: Path) -> None:
        """The run entry and the returned value hold the same counts."""
        report = PytestReport(
            created=0.0,
            duration=0.0,
            exitcode=1,
            root="",
            environment={},
            summary=Summary(collected=2, total=2, failed=2),
        )
        run = _coverage_run(tmp_path, tmp_path)

        finished = finish_coverage_run(
            run, {"files": {}}, report, _verdict(RunStatus.FAILED)
        )

        assert finished.outcome == {
            "failed_collectors": 0,
            "failed_tests": 2,
            "generic_warning": False,
        }
        saved = load_saved(str(tmp_path))
        assert saved is not None
        assert saved["runs"][0]["failed_tests"] == 2

    def test_no_data_clears_and_returns_the_outcome(self, tmp_path: Path) -> None:
        """A run without a report removes what an earlier run saved."""
        write_saved(str(tmp_path), _saved(), None)
        run = _coverage_run(tmp_path, tmp_path)

        finished = finish_coverage_run(run, None, None, _verdict(RunStatus.ERROR))

        assert not (tmp_path / STORE_DIR).exists()
        assert finished.data is None
        assert finished.outcome == {
            "failed_collectors": 0,
            "failed_tests": 0,
            "generic_warning": False,
        }
        assert not finished.notes

    @pytest.mark.parametrize(
        ("data", "target"),
        [
            pytest.param({"files": {}}, os, id="write"),
            pytest.param(None, shutil, id="clear"),
        ],
    )
    def test_oserror_gives_one_note(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        data: dict[str, Any] | None,
        target: Any,
    ) -> None:
        """A failed write or clear doesn't raise."""
        write_saved(str(tmp_path), _saved(), None)
        run = _coverage_run(tmp_path, tmp_path)

        def refuse(*_args: Any, **_kwargs: Any) -> None:
            raise OSError("locked")

        name = "replace" if target is os else "rmtree"
        monkeypatch.setattr(target, name, refuse)

        finished = finish_coverage_run(run, data, None, _verdict())

        assert finished.notes == ["Could not update saved coverage data: locked"]
        assert finished.data == data


class TestFinishedRun:
    """Test what a finished run tells about itself."""

    def test_fail_under_comes_from_the_run(self, tmp_path: Path) -> None:
        """The threshold read before the run reaches the result."""
        run = replace(_coverage_run(tmp_path, tmp_path), fail_under=87.5)

        finished = finish_coverage_run(run, None, None, _verdict())

        assert finished.fail_under == 87.5

    @pytest.mark.parametrize(
        ("data", "expected"),
        [
            pytest.param({"files": {}}, True, id="data"),
            pytest.param(None, False, id="no-data"),
        ],
    )
    def test_has_coverage_data(
        self, tmp_path: Path, data: dict[str, Any] | None, expected: bool
    ) -> None:
        """Only a run that left a report has data."""
        run = _coverage_run(tmp_path, tmp_path)

        finished = finish_coverage_run(run, data, None, _verdict())

        assert finished.has_coverage_data is expected

    def test_digest_without_data_is_none(self, tmp_path: Path) -> None:
        """There is nothing to render without a report."""
        run = _coverage_run(tmp_path, tmp_path)

        finished = finish_coverage_run(run, None, None, _verdict())

        assert finished.digest() is None

    def test_digest_leaves_the_notes_out(self, tmp_path: Path) -> None:
        """Each caller adds the notes by its own rule."""
        run = _coverage_run(tmp_path, tmp_path)
        data = _report({"src/a.py": _file(2, [1])})
        finished = finish_coverage_run(run, data, None, _verdict())
        finished.notes = ["a note of the run"]

        digest = finished.digest(max_modules=5)

        assert digest is not None
        assert "src/a.py" in digest
        assert "a note of the run" not in digest


class TestViewOfRuns:
    """Test the view of several saved runs as one."""

    def test_one_run(self) -> None:
        """A single run is shown as it is."""
        runs = [_run(selection="selection: a", failed_tests=1)]

        assert view_of_runs(runs) == (
            "selection: a",
            {"failed_collectors": 0, "failed_tests": 1, "generic_warning": False},
        )

    def test_two_runs_sum_counts(self) -> None:
        """Selections join with one prefix, and both counts add up."""
        runs = [
            _run(selection="selection: a", failed_collectors=1, failed_tests=2),
            _run(selection="selection: b", failed_collectors=3, failed_tests=4),
        ]

        assert view_of_runs(runs) == (
            "selection: a + b",
            {"failed_collectors": 4, "failed_tests": 6, "generic_warning": False},
        )

    def test_identical_selections_dedupe(self) -> None:
        """The same selection twice is listed once."""
        runs = [_run(selection="selection: a"), _run(selection="selection: a")]

        assert view_of_runs(runs)[0] == "selection: a"

    def test_generic_warning_is_any(self) -> None:
        """One run with the warning is enough."""
        runs = [_run(generic_warning=False), _run(generic_warning=True)]

        assert view_of_runs(runs)[1]["generic_warning"] is True
