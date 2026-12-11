"""Tests for check_task_docs.check_a (Taskfile reachability from the entry-point task)."""

from pathlib import Path

from scripts.lint.py.repo.check_task_docs import check_a
from tests.unit.scripts.conftest import WriteTaskfile


def _write_minimal_target_taskfiles(write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
    for name in ("Taskfile.test.yml", "Taskfile.format.yml"):
        write_taskfile(
            tmp_path,
            f"taskfiles/{name}",
            """
            version: '3'
            tasks:
              all:
                deps: []
            """,
        )


class TestCheckA:
    def test_unreachable_task_fails(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "taskfiles/Taskfile.lint.yml",
            """
            version: '3'
            tasks:
              all:
                deps: [reachable]
              reachable:
                cmds:
                  - echo reachable
              orphan:
                cmds:
                  - echo orphan
            """,
        )
        _write_minimal_target_taskfiles(write_taskfile, tmp_path)

        issues = check_a(tmp_path)

        assert issues == [
            "taskfiles/Taskfile.lint.yml: task 'orphan' is unreachable from 'all' and has no lint:exempt annotation"
        ]

    def test_reachable_task_command_reference_passes(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "taskfiles/Taskfile.lint.yml",
            """
            version: '3'
            tasks:
              all:
                cmds:
                  - task: child
              child:
                cmds:
                  - echo child
            """,
        )
        _write_minimal_target_taskfiles(write_taskfile, tmp_path)

        assert check_a(tmp_path) == []

    def test_manifest_covered_lint_leaf_passes_when_aggregate_reachable(
        self, write_taskfile: WriteTaskfile, tmp_path: Path
    ) -> None:
        write_taskfile(
            tmp_path,
            "taskfiles/Taskfile.lint.yml",
            """
            version: '3'
            tasks:
              all:
                deps: [ux:ts-custom]
              ux:ts-custom:
                cmds:
                  - pnpm exec tsx scripts/lint/ts/repo/run-ts-lints.ts ux
              ux:page-title:
                cmds:
                  - pnpm exec tsx scripts/lint/ts/ux/check-use-page-title.ts frontend/src/pages
            """,
        )
        _write_minimal_target_taskfiles(write_taskfile, tmp_path)
        manifest = tmp_path / "config" / "lint" / "ts-groups.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_text(
            '{"ux":{"aggregateTask":"ux:ts-custom","checks":[{"task":"ux:page-title","script":"scripts/lint/ts/ux/check-use-page-title.ts"}]}}',
            encoding="utf-8",
        )

        assert check_a(tmp_path) == []

    def test_manifest_uncovered_lint_leaf_still_fails(self, write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
        write_taskfile(
            tmp_path,
            "taskfiles/Taskfile.lint.yml",
            """
            version: '3'
            tasks:
              all:
                deps: [ux:ts-custom]
              ux:ts-custom:
                cmds:
                  - pnpm exec tsx scripts/lint/ts/repo/run-ts-lints.ts ux
              ux:page-title:
                cmds:
                  - pnpm exec tsx scripts/lint/ts/ux/check-use-page-title.ts frontend/src/pages
            """,
        )
        _write_minimal_target_taskfiles(write_taskfile, tmp_path)
        manifest = tmp_path / "config" / "lint" / "ts-groups.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_text('{"ux":{"aggregateTask":"ux:ts-custom","checks":[]}}', encoding="utf-8")

        issues = check_a(tmp_path)

        assert len(issues) == 1
        assert "task 'ux:page-title' is unreachable from 'all'" in issues[0]
