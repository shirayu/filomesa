"""Tests for check_task_docs.check_b (lint:all groups documented in tasks docs)."""

from pathlib import Path

from scripts.lint.py.repo.check_task_docs import check_b
from tests.unit.scripts.conftest import WriteTaskfile


class TestCheckB:
    def test_bare_lint_group_dependency_is_documented(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "taskfiles/Taskfile.lint.yml",
            """
            version: '3'
            tasks:
              all:
                deps: [tests]
              tests:
                cmds:
                  - echo tests
            """,
        )
        tasks_md = tmp_path / "docs" / "cross-cutting" / "tasks.md"
        tasks_md.parent.mkdir(parents=True)
        tasks_md.write_text("## lint:tests\n", encoding="utf-8")

        assert check_b(tmp_path, tasks_md) == []

    def test_lint_all_group_missing_from_docs_fails(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "taskfiles/Taskfile.lint.yml",
            """
            version: '3'
            tasks:
              all:
                deps: [backend:architecture]
              backend:architecture:
                cmds:
                  - echo backend
            """,
        )
        tasks_md = tmp_path / "docs" / "cross-cutting" / "tasks.md"
        tasks_md.parent.mkdir(parents=True)
        tasks_md.write_text("# Tasks\n", encoding="utf-8")

        assert check_b(tmp_path, tasks_md) == [
            f"lint:all group 'backend' has no '## lint:backend' section in {tasks_md}"
        ]

    def test_docs_lint_group_without_taskfile_group_fails(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "taskfiles/Taskfile.lint.yml",
            """
            version: '3'
            tasks:
              all:
                deps: []
            """,
        )
        tasks_md = tmp_path / "docs" / "cross-cutting" / "tasks.md"
        tasks_md.parent.mkdir(parents=True)
        tasks_md.write_text("## lint:frontend\n", encoding="utf-8")

        assert check_b(tmp_path, tasks_md) == [
            f"{tasks_md} has '## lint:frontend' but no matching group in lint:all deps"
        ]

    def test_group_section_in_a_second_linked_doc_counts(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "taskfiles/Taskfile.lint.yml",
            """
            version: '3'
            tasks:
              all:
                deps: [backend:architecture]
              backend:architecture:
                cmds:
                  - echo backend
            """,
        )
        tasks_md = tmp_path / "docs" / "cross-cutting" / "tasks.md"
        tasks_md.parent.mkdir(parents=True)
        tasks_md.write_text("# Tasks\n\nSee [Lint Strategy](lint-strategy/README.md).\n", encoding="utf-8")
        lint_strategy_md = tmp_path / "docs" / "cross-cutting" / "lint-strategy" / "README.md"
        lint_strategy_md.parent.mkdir()
        lint_strategy_md.write_text("## lint:backend\n", encoding="utf-8")

        assert check_b(tmp_path, [tasks_md, lint_strategy_md]) == []

    def test_group_missing_from_all_passed_docs_fails(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "taskfiles/Taskfile.lint.yml",
            """
            version: '3'
            tasks:
              all:
                deps: [backend:architecture]
              backend:architecture:
                cmds:
                  - echo backend
            """,
        )
        tasks_md = tmp_path / "docs" / "cross-cutting" / "tasks.md"
        tasks_md.parent.mkdir(parents=True)
        tasks_md.write_text("# Tasks\n", encoding="utf-8")
        lint_strategy_md = tmp_path / "docs" / "cross-cutting" / "lint-strategy" / "README.md"
        lint_strategy_md.parent.mkdir()
        lint_strategy_md.write_text("# Lint Strategy\n", encoding="utf-8")

        assert check_b(tmp_path, [tasks_md, lint_strategy_md]) == [
            f"lint:all group 'backend' has no '## lint:backend' section in {tasks_md} or {lint_strategy_md}"
        ]
