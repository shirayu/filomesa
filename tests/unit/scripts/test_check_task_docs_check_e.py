"""Tests for check_task_docs.check_e (public Task name style)."""

from pathlib import Path

from scripts.lint.py.repo.check_task_docs import check_e
from tests.unit.scripts.conftest import WriteTaskfile


class TestCheckE:
    def test_public_task_name_with_underscore_fails(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks:
              scripts_python:
                desc: "Run Python script tests"
                cmds:
                  - echo tests
            """,
        )

        assert check_e(tmp_path) == [
            "Taskfile.yml: task 'scripts_python' uses underscores; public Task names must use kebab-case"
        ]

    def test_internal_task_name_with_underscore_is_allowed(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks:
              _check_no_repo_env:
                internal: true
                cmds:
                  - echo guard
            """,
        )

        assert check_e(tmp_path) == []

    def test_public_kebab_case_task_name_passes(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks:
              scripts-python:
                desc: "Run Python script tests"
                cmds:
                  - echo tests
            """,
        )

        assert check_e(tmp_path) == []
