"""Tests for check_task_docs.check_c (non-aggregator tasks with cmds must have a desc)."""

from pathlib import Path

from scripts.lint.py.repo.check_task_docs import check_c
from tests.unit.scripts.conftest import WriteTaskfile


class TestCheckC:
    def test_task_with_cmds_and_desc_passes(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks:
              foo:
                desc: "Do foo"
                cmds:
                  - echo foo
            """,
        )
        issues = check_c(tmp_path)
        assert issues == []

    def test_task_with_cmds_missing_desc_fails(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks:
              foo:
                cmds:
                  - echo foo
            """,
        )
        issues = check_c(tmp_path)
        assert any("foo" in i and "no desc" in i for i in issues)

    def test_aggregator_task_deps_only_passes(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks:
              all:
                deps: [foo, bar]
            """,
        )
        issues = check_c(tmp_path)
        assert issues == []

    def test_internal_task_exempt(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks:
              _helper:
                internal: true
                cmds:
                  - echo helper
            """,
        )
        issues = check_c(tmp_path)
        assert issues == []

    def test_lint_exempt_comment_exempt(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks:
              # lint:exempt - manual only
              foo:
                cmds:
                  - echo foo
            """,
        )
        issues = check_c(tmp_path)
        assert issues == []

    def test_task_with_deps_and_cmds_requires_desc(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks:
              foo:
                deps: [bar]
                cmds:
                  - echo foo
            """,
        )
        issues = check_c(tmp_path)
        assert any("foo" in i and "no desc" in i for i in issues)

    def test_missing_taskfile_skipped(self, tmp_path: Path) -> None:
        # No files written — ALL_TASKFILES paths don't exist
        issues = check_c(tmp_path)
        assert issues == []

    def test_reports_correct_taskfile_path(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        (tmp_path / "taskfiles").mkdir()
        write_taskfile(
            tmp_path,
            "taskfiles/Taskfile.lint.yml",
            """
            version: '3'
            tasks:
              style:ruff:
                cmds:
                  - ruff check .
            """,
        )
        issues = check_c(tmp_path)
        assert any("taskfiles/Taskfile.lint.yml" in i for i in issues)
