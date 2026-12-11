"""CLI entry point for workflow sample coverage linting."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from scripts.lint.py.contracts.check_workflow_sample_coverage_core import (
    FORMAT_HUMAN,
    FORMAT_LINE,
    CoverageHit,
    CoverageIssue,
    CoverageItem,
    CoveragePolicy,
    CoverageReport,
    CoverageStatus,
    HitCategory,
    collect_coverage,
    evaluate_coverage,
    format_issues,
    iter_files,
)
from scripts.lint.py.contracts.check_workflow_sample_coverage_policy import (
    DEFAULT_POLICY,
    validate_policy_contract_sync,
)


def _coverage_percent(covered: int, total: int) -> float:
    if total == 0:
        return 100.0
    return round((covered / total) * 100, 2)


def _hit_key(hit: CoverageHit) -> tuple[str, str]:
    return (str(hit.category), hit.item)


def _item_key(item: CoverageItem) -> tuple[str, str]:
    return (str(item.category), item.name)


def _hit_to_payload(hit: CoverageHit) -> dict[str, object]:
    return {
        "category": str(hit.category),
        "item": hit.item,
        "path": str(hit.path),
        "workflow_id": hit.workflow_id,
        "event_id": hit.event_id,
        "step_id": hit.step_id,
    }


def _issue_to_payload(issue: CoverageIssue) -> dict[str, object]:
    return {
        "code": str(issue.code),
        "severity": str(issue.severity),
        "category": issue.category,
        "item": issue.item,
        "message": issue.message,
        "path": str(issue.path) if issue.path is not None else None,
    }


def _coverage_bucket(items: list[CoverageItem], covered_keys: set[tuple[str, str]]) -> dict[str, object]:
    missing = [item.name for item in items if _item_key(item) not in covered_keys]
    covered = len(items) - len(missing)
    return {
        "total": len(items),
        "covered": covered,
        "missing": len(missing),
        "coverage_percent": _coverage_percent(covered, len(items)),
        "missing_items": missing,
    }


def _category_payload(
    category: str,
    items: list[CoverageItem],
    hits_by_key: dict[tuple[str, str], list[CoverageHit]],
    covered_keys: set[tuple[str, str]],
) -> dict[str, object]:
    by_status: dict[str, object] = {}
    for status in CoverageStatus:
        status_items = [item for item in items if item.status == status]
        if status == CoverageStatus.EXCLUDED:
            by_status[str(status)] = {"total": len(status_items)}
        else:
            by_status[str(status)] = _coverage_bucket(status_items, covered_keys)

    item_payloads: list[dict[str, object]] = []
    for item in items:
        item_hits = hits_by_key.get(_item_key(item), [])
        item_payloads.append(
            {
                "name": item.name,
                "status": str(item.status),
                "covered": bool(item_hits),
                "hit_count": len(item_hits),
                "files": sorted({str(hit.path) for hit in item_hits}),
                "hits": [_hit_to_payload(hit) for hit in item_hits],
                "reason": item.reason,
            }
        )

    return {
        "category": category,
        "by_status": by_status,
        "items": item_payloads,
    }


def _build_coverage_payload(
    report: CoverageReport,
    policy: CoveragePolicy,
    issues: list[CoverageIssue],
) -> dict[str, object]:
    hits_by_key: dict[tuple[str, str], list[CoverageHit]] = {}
    for hit in report.hits:
        hits_by_key.setdefault(_hit_key(hit), []).append(hit)

    covered_keys = {key for key in hits_by_key if key[0] != str(HitCategory.PATTERN)}
    required = [item for item in policy.items if item.status == CoverageStatus.REQUIRED]
    recommended = [item for item in policy.items if item.status == CoverageStatus.RECOMMENDED]
    categories = {
        category: _category_payload(
            category,
            [item for item in policy.items if str(item.category) == category],
            hits_by_key,
            covered_keys,
        )
        for category in sorted({str(item.category) for item in policy.items})
    }

    return {
        "schema_version": 1,
        "kind": "workflow_sample_coverage",
        "files": {
            "total": len(report.files),
            "paths": [str(path) for path in report.files],
        },
        "summary": {
            "required": _coverage_bucket(required, covered_keys),
            "recommended": _coverage_bucket(recommended, covered_keys),
            "issues": {
                "errors": sum(1 for issue in issues if str(issue.severity) == "ERROR"),
                "warnings": sum(1 for issue in issues if str(issue.severity) == "WARNING"),
            },
        },
        "categories": categories,
        "hits": [_hit_to_payload(hit) for hit in report.hits],
        "patterns": [_hit_to_payload(hit) for hit in report.hits if hit.category == HitCategory.PATTERN],
        "issues": [_issue_to_payload(issue) for issue in issues],
    }


def _write_coverage_file(
    output_path: Path,
    report: CoverageReport,
    policy: CoveragePolicy,
    issues: list[CoverageIssue],
) -> None:
    payload = _build_coverage_payload(report, policy, issues)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check workflow sample coverage for contract examples.")
    parser.add_argument(
        "--format",
        choices=[FORMAT_HUMAN, FORMAT_LINE],
        default=FORMAT_HUMAN,
        help="Output format: human or line.",
    )
    parser.add_argument(
        "--paths",
        nargs="+",
        required=True,
        help="Glob paths to workflow sample JSON files.",
    )
    parser.add_argument(
        "--fail-on-warning",
        action="store_true",
        help="Return a non-zero exit code when recommended coverage is missing.",
    )
    parser.add_argument(
        "--coverage-output",
        type=Path,
        help="Write workflow sample coverage metrics as JSON.",
    )
    return parser.parse_args()


def run_check(
    paths: Sequence[str],
    *,
    fail_on_warning: bool = False,
) -> tuple[list[Path], CoverageReport, list[CoverageIssue]]:
    """Collect workflow sample coverage and policy issues for the given glob paths."""
    files = iter_files(list(paths))
    if not files:
        policy_issues = validate_policy_contract_sync(DEFAULT_POLICY)
        empty_report = CoverageReport(files=[], hits=[], read_issues=[])
        return files, empty_report, policy_issues

    report = collect_coverage(files)
    issues = validate_policy_contract_sync(DEFAULT_POLICY)
    issues.extend(evaluate_coverage(report, DEFAULT_POLICY, fail_on_warning=fail_on_warning))
    return files, report, issues


def main() -> int:
    try:
        args = _parse_args()
        paths = list(cast(Sequence[str], args.paths))
        output_format = cast(str, args.format)
        fail_on_warning = cast(bool, args.fail_on_warning)
        coverage_output = cast(Path | None, args.coverage_output)
        files, report, issues = run_check(paths, fail_on_warning=fail_on_warning)
        if not files:
            if coverage_output is not None:
                _write_coverage_file(coverage_output, report, DEFAULT_POLICY, issues)
            if issues:
                print(format_issues(issues, output_format))
                return 1
            print("No workflow sample JSON files found.")
            return 0

        if coverage_output is not None:
            _write_coverage_file(coverage_output, report, DEFAULT_POLICY, issues)
        if issues:
            if output_format != FORMAT_LINE:
                print(f"Workflow sample coverage checked ({len(files)} files).")
            print(format_issues(issues, output_format))
            if any(issue.severity == "ERROR" for issue in issues):
                return 1
            return 1 if fail_on_warning else 0

        print(f"Workflow sample coverage check passed ({len(files)} files).")
        return 0
    except Exception as error:
        print(f"Workflow sample coverage check execution error: {error}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
