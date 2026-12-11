"""Tests for workflow definition lint CLI (iter_files and main)."""

import argparse
import json
from pathlib import Path

import pytest

from scripts.lint.py.contracts import check_workflow_definitions, check_workflow_definitions_core


def _write_workflow(path: Path, *, trigger: str, step_type: str = "step.set.var") -> None:
    payload = {
        "schema_version": 4,
        "id": "00000000-0000-4000-8000-000000000001",
        "name": "set defaults",
        "enabled": True,
        "events": [{"id": "e1", "trigger": trigger, "steps": [{"type": step_type, "params": {"key": "v"}}]}],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def _minimal_payload(*, trigger: str = "trigger.chat.before_stream_start") -> dict[str, object]:
    return {
        "schema_version": 4,
        "id": "00000000-0000-4000-8000-000000000001",
        "name": "set defaults",
        "enabled": True,
        "events": [
            {
                "id": "e1",
                "trigger": trigger,
                "steps": [{"type": "step.set.var", "params": {"key": "v"}}],
            }
        ],
    }


def _build_args(**overrides: object) -> argparse.Namespace:
    return argparse.Namespace(
        format=overrides.get("format", check_workflow_definitions.FORMAT_HUMAN),
        paths=overrides.get("paths", ["workflow.json"]),
        exclude_dirs=overrides.get("exclude_dirs", ["node_modules", "dist", "tmp"]),
    )


class TestIterFiles:
    def test_excludes_default_directories(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(tmp_path)
        included = Path("frontend/src/features/chat/automation/workflows/ok.workflow.json")
        excluded = Path("tmp/workflow.json")
        included.parent.mkdir(parents=True, exist_ok=True)
        excluded.parent.mkdir(parents=True, exist_ok=True)
        _write_workflow(included, trigger="trigger.chat.before_stream_start")
        _write_workflow(excluded, trigger="trigger.chat.before_stream_start")

        files = check_workflow_definitions_core.iter_files(
            ["**/*.json"],
            excluded_dirs={"tmp", "dist", "node_modules"},
        )

        assert files == [included]

    def test_paths_argument_overrides_default_patterns(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.chdir(tmp_path)
        default_path = Path("frontend/src/features/chat/automation/workflows/default.workflow.json")
        custom_path = Path("custom/custom.workflow.json")
        default_path.parent.mkdir(parents=True, exist_ok=True)
        custom_path.parent.mkdir(parents=True, exist_ok=True)
        _write_workflow(default_path, trigger="trigger.chat.before_stream_start", step_type="step.run.llm_task")
        _write_workflow(custom_path, trigger="trigger.chat.before_stream_start")

        monkeypatch.setattr(
            check_workflow_definitions,
            "_parse_args",
            lambda: _build_args(paths=["custom/**/*.json"]),
        )

        code = check_workflow_definitions.main()

        assert code == 0
        captured = capsys.readouterr()
        assert "passed (1 files)" in captured.out


class TestMain:
    def test_main_returns_0_for_warning_only_workflow_lint(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.chdir(tmp_path)
        payload = _minimal_payload(trigger="trigger.chat.session_opened")
        events = payload["events"]
        assert isinstance(events, list)
        events[0]["steps"] = [  # pyright: ignore[reportIndexIssue]  # dict[str, object] list item
            {
                "type": "step.ui.show_interaction",
                "params": {
                    "interaction_id": "welcome",
                    "interaction_kind": "action",
                    "component": "button",
                    "label": "Continue",
                },
            },
            {"type": "step.set.var", "params": {"name": "x", "value": "{{step_result.interaction_id}}"}},
        ]
        Path("workflow.json").write_text(json.dumps(payload), encoding="utf-8")
        monkeypatch.setattr(
            check_workflow_definitions,
            "_parse_args",
            lambda: _build_args(),
        )

        code = check_workflow_definitions.main()

        assert code == 0
        captured = capsys.readouterr()
        assert "references step_result" in captured.out

    def test_main_line_format_outputs_rule_line(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.chdir(tmp_path)
        Path("workflow.json").write_text("{invalid", encoding="utf-8")
        monkeypatch.setattr(
            check_workflow_definitions,
            "_parse_args",
            lambda: _build_args(format=check_workflow_definitions.FORMAT_LINE),
        )

        code = check_workflow_definitions.main()

        assert code == 1
        captured = capsys.readouterr()
        assert "WFL001 workflow.json:1 json invalid JSON" in captured.out

    def test_main_returns_2_on_execution_error(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        def _raise_boom(_: list[str], *, excluded_dirs: set[str]) -> list[Path]:
            del excluded_dirs
            raise RuntimeError("boom")

        monkeypatch.setattr(check_workflow_definitions, "_parse_args", lambda: _build_args())
        monkeypatch.setattr(check_workflow_definitions, "iter_files", _raise_boom)

        code = check_workflow_definitions.main()

        assert code == 2
        captured = capsys.readouterr()
        assert "execution error: boom" in captured.out

    def test_main_no_files_found(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(
            check_workflow_definitions,
            "_parse_args",
            lambda: _build_args(paths=["nonexistent/**/*.json"]),
        )

        code = check_workflow_definitions.main()

        assert code == 0
        captured = capsys.readouterr()
        assert "No workflow JSON files found" in captured.out

    def test_main_warning_only_returns_0(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.chdir(tmp_path)
        payload = _minimal_payload()
        events = payload["events"]
        assert isinstance(events, list)
        events[0]["steps"] = [  # pyright: ignore[reportIndexIssue]  # dict[str, object] list item
            {
                "type": "step.run.llm_task",
                "params": {"model": "claude-haiku-4-5-20251001", "prompt_template": "hi"},
            }
        ]
        Path("workflow.json").write_text(json.dumps(payload), encoding="utf-8")
        monkeypatch.setattr(
            check_workflow_definitions,
            "_parse_args",
            lambda: _build_args(),
        )

        code = check_workflow_definitions.main()

        assert code == 0

    def test_parse_args_default_exclude_dirs(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        import sys

        monkeypatch.setattr(sys, "argv", ["check_workflow_definitions", "--paths", "**/*.json"])
        args = check_workflow_definitions._parse_args()

        assert "node_modules" in args.exclude_dirs
        assert "dist" in args.exclude_dirs
        assert "tmp" in args.exclude_dirs

    def test_parse_args_line_format(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        import sys

        monkeypatch.setattr(sys, "argv", ["check_workflow_definitions", "--paths", "**/*.json", "--format", "line"])
        args = check_workflow_definitions._parse_args()

        assert args.format == check_workflow_definitions.FORMAT_LINE
