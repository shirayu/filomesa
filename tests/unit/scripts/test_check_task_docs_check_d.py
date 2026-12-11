"""Tests for check_task_docs.check_d (doc `task <name>` references must exist)."""

from pathlib import Path
from textwrap import dedent

from scripts.lint.py.repo.check_task_docs import (
    _task_refs_from_code,
    check_d,
    collect_available_task_names,
    extract_doc_task_references,
)
from tests.unit.scripts.conftest import WriteTaskfile


class TestCheckD:
    def test_task_refs_skip_output_option_value(self) -> None:
        refs = _task_refs_from_code("task -o group --output-group-error-only lint")

        assert refs == ["lint"]

    def test_task_refs_stop_at_shell_separator_for_each_task_command(self) -> None:
        refs = _task_refs_from_code("task lint && task test ; task build | rg ok")

        assert refs == ["lint", "test", "build"]

    def test_fenced_shell_and_inline_code_references_are_collected(self, tmp_path: Path) -> None:
        docs = tmp_path / "docs"
        docs.mkdir()
        (docs / "README.md").write_text(
            dedent(
                """
                Run `task lint` first.

                ```zsh
                task test
                ```
                """
            ),
            encoding="utf-8",
        )

        assert extract_doc_task_references(docs) == [
            (docs / "README.md", 2, "lint"),
            (docs / "README.md", 5, "test"),
        ]

    def test_collects_root_and_included_task_names(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        (tmp_path / "taskfiles").mkdir()
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            includes:
              lint: ./taskfiles/Taskfile.lint.yml
            tasks:
              lint:
                cmds:
                  - task: lint:all
            """,
        )
        write_taskfile(
            tmp_path,
            "taskfiles/Taskfile.lint.yml",
            """
            version: '3'
            tasks:
              all:
                deps: [repo:task-docs]
              repo:task-docs:
                desc: "Check docs"
                cmds:
                  - python scripts/lint/py/repo/check_task_docs.py
              _helper:
                internal: true
                cmds:
                  - echo helper
            """,
        )

        names = collect_available_task_names(tmp_path)

        assert "lint" in names
        assert "lint:all" in names
        assert "lint:repo:task-docs" in names
        assert "lint:_helper" not in names

    def test_existing_task_reference_passes(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        docs = tmp_path / "docs"
        docs.mkdir()
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks:
              lint:
                desc: "Run lint"
                cmds:
                  - echo lint
            """,
        )
        (docs / "README.md").write_text("Run `task lint` before merging.\n")

        issues = check_d(tmp_path, docs)

        assert issues == []

    def test_missing_task_reference_fails(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        docs = tmp_path / "docs"
        docs.mkdir()
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks:
              lint:
                desc: "Run lint"
                cmds:
                  - echo lint
            """,
        )
        (docs / "README.md").write_text("Run `task lint:missing` before merging.\n")

        issues = check_d(tmp_path, docs)

        assert issues == ["docs/README.md:1: task 'lint:missing' is referenced in docs but is not defined"]

    def test_fenced_code_block_reference_is_checked(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        docs = tmp_path / "docs"
        docs.mkdir()
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks:
              lint:
                desc: "Run lint"
                cmds:
                  - echo lint
            """,
        )
        (docs / "README.md").write_text(
            dedent(
                """
                ```bash
                task -o group --output-group-error-only lint
                task --list-all | rg lint
                ```
                """
            )
        )

        assert extract_doc_task_references(docs) == [(docs / "README.md", 3, "lint")]
        assert check_d(tmp_path, docs) == []

    def test_plain_text_task_phrase_is_ignored(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        docs = tmp_path / "docs"
        docs.mkdir()
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks: {}
            """,
        )
        (docs / "README.md").write_text("AsyncTaskSupervisor handles shared task tracking.\n")

        assert extract_doc_task_references(docs) == []
        assert check_d(tmp_path, docs) == []

    def test_non_shell_fenced_code_block_is_ignored(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        docs = tmp_path / "docs"
        docs.mkdir()
        write_taskfile(
            tmp_path,
            "Taskfile.yml",
            """
            version: '3'
            tasks: {}
            """,
        )
        (docs / "README.md").write_text(
            dedent(
                """
                ```txt
                AsyncTaskSupervisor  <- shared: task tracking, isolation
                ```
                """
            )
        )

        assert extract_doc_task_references(docs) == []
        assert check_d(tmp_path, docs) == []
