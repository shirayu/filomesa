"""Tests for workflow sample coverage linting."""

import argparse
import json
from pathlib import Path

import pytest

from scripts.lint.py.contracts import check_workflow_sample_coverage
from scripts.lint.py.contracts.check_workflow_sample_coverage_core import (
    FORMAT_LINE,
    CoverageCategory,
    CoverageHit,
    CoverageIssue,
    CoverageItem,
    CoveragePolicy,
    CoverageReport,
    CoverageStatus,
    HitCategory,
    collect_coverage,
    evaluate_coverage,
    iter_files,
)
from scripts.lint.py.contracts.check_workflow_sample_coverage_policy import (
    DEFAULT_POLICY,
    validate_policy_contract_sync,
)


def _workflow(
    *,
    trigger: str = "trigger.chat.before_stream_start",
    steps: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    return {
        "schema_version": 4,
        "id": "00000000-0000-4000-8000-000000000001",
        "name": "sample",
        "enabled": True,
        "events": [
            {
                "id": "e1",
                "trigger": trigger,
                "steps": steps or [{"id": "s1", "type": "step.set.system", "params": {"content": "x"}}],
            }
        ],
    }


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _policy(*items: CoverageItem) -> CoveragePolicy:
    return CoveragePolicy(items=list(items))


def _item(category: CoverageCategory, name: str, status: CoverageStatus) -> CoverageItem:
    return CoverageItem(category=category, name=name, status=status)


def _build_args(**overrides: object) -> argparse.Namespace:
    return argparse.Namespace(
        format=overrides.get("format", "human"),
        paths=overrides.get("paths", ["workflow.json"]),
        fail_on_warning=overrides.get("fail_on_warning", False),
        coverage_output=overrides.get("coverage_output"),
    )


def _no_policy_sync(_: CoveragePolicy) -> list[CoverageIssue]:
    return []


class TestCollectCoverage:
    def test_records_trigger_step_and_ui_pair_hits(self, tmp_path: Path) -> None:
        path = tmp_path / "workflow.json"
        _write_json(
            path,
            _workflow(
                trigger="trigger.chat.session_opened",
                steps=[
                    {
                        "id": "show",
                        "type": "step.ui.show_interaction",
                        "params": {
                            "interaction_kind": "action",
                            "component": "button",
                        },
                    }
                ],
            ),
        )

        report = collect_coverage([path])

        assert {hit.category for hit in report.hits} == {"trigger", "step", "ui_pair"}
        assert ("trigger", "trigger.chat.session_opened") in {(hit.category, hit.item) for hit in report.hits}
        assert ("step", "step.ui.show_interaction") in {(hit.category, hit.item) for hit in report.hits}
        assert ("ui_pair", "action/button") in {(hit.category, hit.item) for hit in report.hits}

    def test_records_multiple_events_and_root_array(self, tmp_path: Path) -> None:
        path = tmp_path / "workflows.json"
        first = _workflow(trigger="trigger.chat.before_stream_start")
        second = _workflow(trigger="trigger.chat.stream_finished")
        _write_json(path, [first, second])

        report = collect_coverage([path])

        trigger_hits = [hit.item for hit in report.hits if hit.category == "trigger"]
        assert trigger_hits == ["trigger.chat.before_stream_start", "trigger.chat.stream_finished"]

    def test_invalid_json_becomes_read_issue(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.json"
        path.write_text("{invalid", encoding="utf-8")

        report = collect_coverage([path])

        assert report.hits == []
        assert len(report.read_issues) == 1
        assert report.read_issues[0].code == "WSC900"
        assert report.read_issues[0].severity == "ERROR"


class TestEvaluateCoverage:
    def test_returns_no_issues_when_required_item_is_covered(self, tmp_path: Path) -> None:
        report = CoverageReport(
            files=[tmp_path / "workflow.json"],
            hits=[],
            read_issues=[],
        )
        report.hits.append(
            CoverageHit(
                category=HitCategory.TRIGGER,
                item="trigger.chat.session_opened",
                path=tmp_path / "workflow.json",
            )
        )
        policy = _policy(_item(CoverageCategory.TRIGGER, "trigger.chat.session_opened", CoverageStatus.REQUIRED))

        issues = evaluate_coverage(report, policy)

        assert issues == []

    def test_missing_required_trigger_is_error(self) -> None:
        report = CoverageReport(files=[], hits=[], read_issues=[])
        policy = _policy(_item(CoverageCategory.TRIGGER, "trigger.chat.session_opened", CoverageStatus.REQUIRED))

        issues = evaluate_coverage(report, policy)

        assert [(issue.code, issue.severity) for issue in issues] == [("WSC001", "ERROR")]

    def test_missing_required_step_is_error(self) -> None:
        report = CoverageReport(files=[], hits=[], read_issues=[])
        policy = _policy(_item(CoverageCategory.STEP, "step.set.system", CoverageStatus.REQUIRED))

        issues = evaluate_coverage(report, policy)

        assert [(issue.code, issue.severity) for issue in issues] == [("WSC002", "ERROR")]

    def test_missing_required_ui_pair_is_error(self) -> None:
        report = CoverageReport(files=[], hits=[], read_issues=[])
        policy = _policy(_item(CoverageCategory.UI_PAIR, "action/button", CoverageStatus.REQUIRED))

        issues = evaluate_coverage(report, policy)

        assert [(issue.code, issue.severity) for issue in issues] == [("WSC003", "ERROR")]

    def test_missing_recommended_item_is_warning(self) -> None:
        report = CoverageReport(files=[], hits=[], read_issues=[])
        policy = _policy(_item(CoverageCategory.STEP, "step.transform.text", CoverageStatus.RECOMMENDED))

        issues = evaluate_coverage(report, policy)

        assert [(issue.code, issue.severity) for issue in issues] == [("WSC010", "WARNING")]

    def test_missing_excluded_item_is_ignored(self) -> None:
        report = CoverageReport(files=[], hits=[], read_issues=[])
        policy = _policy(_item(CoverageCategory.STEP, "step.control.pause_generation", CoverageStatus.EXCLUDED))

        issues = evaluate_coverage(report, policy)

        assert issues == []

    def test_current_workflow_samples_cover_required_contract_items(self) -> None:
        files = sorted(Path("examples/workflow").glob("**/*.json"))

        report = collect_coverage(files)
        issues = validate_policy_contract_sync(DEFAULT_POLICY)
        issues.extend(evaluate_coverage(report, DEFAULT_POLICY))

        assert [issue for issue in issues if issue.severity == "ERROR"] == []

    def test_default_policy_matches_contract_enums(self) -> None:
        assert validate_policy_contract_sync(DEFAULT_POLICY) == []


class TestCli:
    def test_iter_files_expands_quoted_glob(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(tmp_path)
        _write_json(Path("examples/workflow/a.json"), _workflow())
        _write_json(Path("examples/workflow/nested/b.json"), _workflow())

        files = iter_files(["examples/workflow/**/*.json"])

        assert files == [Path("examples/workflow/a.json"), Path("examples/workflow/nested/b.json")]

    def test_main_returns_0_for_warning_only(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.chdir(tmp_path)
        _write_json(Path("workflow.json"), _workflow())
        policy = _policy(_item(CoverageCategory.STEP, "step.transform.text", CoverageStatus.RECOMMENDED))
        monkeypatch.setattr(check_workflow_sample_coverage, "DEFAULT_POLICY", policy)
        monkeypatch.setattr(check_workflow_sample_coverage, "validate_policy_contract_sync", _no_policy_sync)
        monkeypatch.setattr(check_workflow_sample_coverage, "_parse_args", lambda: _build_args())

        code = check_workflow_sample_coverage.main()

        assert code == 0
        captured = capsys.readouterr()
        assert "WSC010" in captured.out

    def test_main_writes_coverage_output(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.chdir(tmp_path)
        coverage_output = Path("coverage/workflow/coverage.json")
        _write_json(Path("workflow.json"), _workflow())
        policy = _policy(
            _item(CoverageCategory.TRIGGER, "trigger.chat.before_stream_start", CoverageStatus.REQUIRED),
            _item(CoverageCategory.STEP, "step.set.system", CoverageStatus.REQUIRED),
            _item(CoverageCategory.UI_PAIR, "confirmation/button", CoverageStatus.RECOMMENDED),
        )
        monkeypatch.setattr(check_workflow_sample_coverage, "DEFAULT_POLICY", policy)
        monkeypatch.setattr(check_workflow_sample_coverage, "validate_policy_contract_sync", _no_policy_sync)
        monkeypatch.setattr(
            check_workflow_sample_coverage,
            "_parse_args",
            lambda: _build_args(coverage_output=coverage_output),
        )

        code = check_workflow_sample_coverage.main()

        assert code == 0
        payload = json.loads(coverage_output.read_text(encoding="utf-8"))
        assert payload["schema_version"] == 1
        assert payload["kind"] == "workflow_sample_coverage"
        assert payload["files"] == {"paths": ["workflow.json"], "total": 1}
        assert payload["summary"]["required"] == {
            "coverage_percent": 100.0,
            "covered": 2,
            "missing": 0,
            "missing_items": [],
            "total": 2,
        }
        assert payload["summary"]["recommended"] == {
            "coverage_percent": 0.0,
            "covered": 0,
            "missing": 1,
            "missing_items": ["confirmation/button"],
            "total": 1,
        }
        assert payload["summary"]["issues"] == {"errors": 0, "warnings": 1}
        assert payload["categories"]["trigger"]["by_status"]["required"]["covered"] == 1
        assert payload["categories"]["step"]["items"][0]["hits"][0]["step_id"] == "s1"
        assert payload["categories"]["ui_pair"]["items"][0]["covered"] is False
        assert payload["issues"][0]["code"] == "WSC010"
        assert payload["hits"][0]["category"] == "trigger"

    def test_main_returns_1_for_warning_when_fail_on_warning_is_set(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.chdir(tmp_path)
        _write_json(Path("workflow.json"), _workflow())
        policy = _policy(_item(CoverageCategory.STEP, "step.transform.text", CoverageStatus.RECOMMENDED))
        monkeypatch.setattr(check_workflow_sample_coverage, "DEFAULT_POLICY", policy)
        monkeypatch.setattr(check_workflow_sample_coverage, "validate_policy_contract_sync", _no_policy_sync)
        monkeypatch.setattr(
            check_workflow_sample_coverage,
            "_parse_args",
            lambda: _build_args(fail_on_warning=True),
        )

        code = check_workflow_sample_coverage.main()

        assert code == 1

    def test_main_line_format_outputs_rule_line(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.chdir(tmp_path)
        Path("workflow.json").write_text("{invalid", encoding="utf-8")
        monkeypatch.setattr(
            check_workflow_sample_coverage,
            "_parse_args",
            lambda: _build_args(format=FORMAT_LINE),
        )

        code = check_workflow_sample_coverage.main()

        assert code == 1
        captured = capsys.readouterr()
        assert "WSC900 workflow.json:1 read json invalid JSON" in captured.out

    def test_main_returns_0_when_no_files_are_found(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(check_workflow_sample_coverage, "_parse_args", lambda: _build_args(paths=["none/*.json"]))

        code = check_workflow_sample_coverage.main()

        assert code == 0
        captured = capsys.readouterr()
        assert "No workflow sample JSON files found." in captured.out

    def test_main_returns_2_on_execution_error(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        def _raise_boom(_: list[str]) -> list[Path]:
            raise RuntimeError("boom")

        monkeypatch.setattr(check_workflow_sample_coverage, "_parse_args", lambda: _build_args())
        monkeypatch.setattr(check_workflow_sample_coverage, "iter_files", _raise_boom)

        code = check_workflow_sample_coverage.main()

        assert code == 2
        captured = capsys.readouterr()
        assert "execution error: boom" in captured.out
