"""Check regular-expression candidates against the reviewed usage policy."""

import argparse
import ast
import json
import sys
from collections import Counter
from pathlib import Path
from typing import cast

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, ValidationError

from filomesa.infrastructure.console import rich_console
from scripts.lint.py.architecture.regex_usage_justification import (
    PlaywrightRegexJustifier,
    has_justification_comment,
    is_field_pattern,
    module_aliases,
)

DEFAULT_POLICY_PATH = Path("config/policy/regex-usage.json")
PYTHON_KINDS = frozenset({"python-re-import", "python-re-api", "python-schema-pattern"})
DISPOSITIONS = frozenset(
    {
        "replace",
        "public-contract-exception",
        "generated-contract-exception",
        "analysis-implementation-exception",
        "migration-pending",
    }
)


class Candidate(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: str
    line: int
    column: int
    kind: str
    justified: bool = False


class Issue(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: str
    line: int | None
    column: int | None
    message: str
    severity: str = "error"


class PolicyRow(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: StrictStr
    source_locator: StrictStr
    scope: StrictStr
    construct_: StrictStr = Field(alias="construct")
    candidate_counts: dict[StrictStr, StrictInt]
    disposition: StrictStr
    owner: StrictStr
    source_of_truth: StrictStr
    generator: StrictStr
    consumer: StrictStr
    proof: StrictStr
    status: StrictStr
    introduced_by: StrictStr
    expiry_or_follow_up: StrictStr


def _relative_path(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _collect_file_candidates(root: Path, path: Path) -> list[Candidate]:
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    tree = ast.parse(source, filename=str(path))
    modules, members = module_aliases(tree)
    justifier = PlaywrightRegexJustifier(tree, lines, modules, members)
    relative = _relative_path(root, path)
    candidates: list[Candidate] = []
    import_nodes: list[ast.Import | ast.ImportFrom] = []

    def add(node: ast.Import | ast.ImportFrom | ast.Call, kind: str, *, justified: bool = False) -> None:
        justified = justified or has_justification_comment(lines, node.lineno)
        candidates.append(
            Candidate(path=relative, line=node.lineno, column=node.col_offset + 1, kind=kind, justified=justified)
        )

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import) and any(alias.name == "re" for alias in node.names):
                import_nodes.append(node)
            elif isinstance(node, ast.ImportFrom) and node.module == "re":
                import_nodes.append(node)
            continue
        if not isinstance(node, ast.Call):
            continue
        if is_field_pattern(node):
            add(node, "python-schema-pattern", justified=True)
            continue
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            if node.func.value.id in modules:
                add(node, "python-re-api", justified=justifier.is_justified(node))
        elif isinstance(node.func, ast.Name) and node.func.id in members:
            add(node, "python-re-api", justified=justifier.is_justified(node))

    all_api_candidates_justified = all(
        candidate.justified for candidate in candidates if candidate.kind == "python-re-api"
    )
    for node in import_nodes:
        add(node, "python-re-import", justified=all_api_candidates_justified)
    return candidates


def _python_files(root: Path, scope: str) -> list[Path]:
    if scope == "backend":
        directories = [root / "filomesa"]
    elif scope == "non-production":
        directories = [root / "scripts", root / "tests"]
    else:
        raise ValueError(f"unknown scope: {scope}")
    return sorted(path for directory in directories if directory.exists() for path in directory.rglob("*.py"))


def _load_policy(policy_path: Path) -> tuple[list[PolicyRow], list[Issue]]:
    try:
        payload_value: object = json.loads(policy_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return [], [
            Issue(
                path=policy_path.as_posix(), line=None, column=None, message=f"cannot read regex usage policy: {error}"
            )
        ]
    if not isinstance(payload_value, dict):
        return [], [
            Issue(
                path=policy_path.as_posix(),
                line=None,
                column=None,
                message="regex usage policy must contain version 1 and rows",
            )
        ]
    payload = cast(dict[str, object], payload_value)
    rows_value = payload.get("rows")
    if payload.get("version") != 1 or not isinstance(rows_value, list):
        return [], [
            Issue(
                path=policy_path.as_posix(),
                line=None,
                column=None,
                message="regex usage policy must contain version 1 and rows",
            )
        ]
    row_values: list[object] = cast(list[object], rows_value)
    if not all(isinstance(row, dict) for row in row_values):
        return [], [
            Issue(
                path=policy_path.as_posix(), line=None, column=None, message="regex usage policy rows must be objects"
            )
        ]
    try:
        rows = [PolicyRow.model_validate(row) for row in row_values]
    except ValidationError as error:
        return [], [
            Issue(
                path=policy_path.as_posix(),
                line=None,
                column=None,
                message=f"invalid regex usage policy row: {error}",
            )
        ]
    return rows, []


def _exception_contract_issues(root: Path, row: PolicyRow) -> list[Issue]:
    if row.disposition not in {
        "public-contract-exception",
        "generated-contract-exception",
        "analysis-implementation-exception",
    }:
        return []

    def row_issue(message: str) -> Issue:
        return Issue(path=row.source_locator, line=None, column=None, message=message)

    issues: list[Issue] = []
    source = row.source_locator
    expected: tuple[str, str, str] | None = None
    if row.disposition == "public-contract-exception" and (
        source == "filomesa/domain/value_objects/workflow_definition_models.py"
        or source.startswith("frontend/src/features/chat/automation/")
    ):
        expected = (row.source_locator, "workflow-runtime", "workflow type generator")
    elif row.disposition == "generated-contract-exception":
        if source.startswith("filomesa/domain/"):
            expected = (row.source_locator, "backend-domain", "OpenAPI generation")
        elif source.startswith(("frontend/src/types/api/", "frontend/src/types/setup-api/")):
            expected = ("backend OpenAPI schema", "api-contracts", "openapi-ts")
        elif source == "frontend/src/types/semantic-types.gen.ts":
            expected = ("config/policy/semantic-types.json", "semantic-types", "semantic type generator")
    elif row.disposition == "analysis-implementation-exception":
        if source == "filomesa/infrastructure/database/migrations.py":
            expected = (row.source_locator, "database-tooling", "none")
        elif source == "filomesa/infrastructure/server/startup_report.py":
            expected = (row.source_locator, "server-runtime", "none")
        elif source == "frontend/src/test/utils/semantic-type-builders.ts":
            expected = (row.source_locator, "frontend-test-support", "none")

    if expected is None:
        issues.append(row_issue(f"exception source is not covered by its disposition contract: {row.id}"))
        return issues

    expected_source, expected_owner, expected_generator = expected
    if (row.source_of_truth, row.owner, row.generator) != (expected_source, expected_owner, expected_generator):
        issues.append(row_issue(f"exception metadata does not match its source contract: {row.id}"))
    if row.source_of_truth != "backend OpenAPI schema" and not (root / row.source_of_truth).is_file():
        issues.append(row_issue(f"exception source_of_truth does not exist: {row.id}"))
    if not (root / row.proof).is_file():
        issues.append(row_issue(f"exception proof does not exist: {row.id}"))
    return issues


def _validate_rows(root: Path, rows: list[PolicyRow], language: str) -> list[Issue]:
    issues: list[Issue] = []
    seen: set[tuple[str, str]] = set()
    for row in rows:
        issues.extend(_exception_contract_issues(root, row))
        key = (row.scope, row.source_locator)
        if key in seen:
            issues.append(
                Issue(
                    path="config/policy/regex-usage.json",
                    line=None,
                    column=None,
                    message=f"duplicate regex usage row: {key[0]} {key[1]}",
                )
            )
        seen.add(key)
        if row.scope not in {"backend", "frontend"}:
            issues.append(
                Issue(
                    path="config/policy/regex-usage.json",
                    line=None,
                    column=None,
                    message=f"unknown scope for {row.id}",
                )
            )
            continue
        if row.construct_ != f"{language}-ast-candidate-set":
            continue
        counts = row.candidate_counts
        if not counts or any(value < 1 for value in counts.values()):
            issues.append(
                Issue(
                    path="config/policy/regex-usage.json",
                    line=None,
                    column=None,
                    message=f"invalid candidate_counts for {row.id}",
                )
            )
        elif set(counts) - PYTHON_KINDS:
            issues.append(
                Issue(
                    path="config/policy/regex-usage.json",
                    line=None,
                    column=None,
                    message=f"unknown Python candidate kind for {row.id}",
                )
            )
        if row.disposition not in DISPOSITIONS:
            issues.append(
                Issue(
                    path="config/policy/regex-usage.json",
                    line=None,
                    column=None,
                    message=f"unknown disposition for {row.id}",
                )
            )
        if row.disposition == "migration-pending" and row.expiry_or_follow_up in {"none", "never"}:
            issues.append(
                Issue(
                    path="config/policy/regex-usage.json",
                    line=None,
                    column=None,
                    message=f"migration-pending row has no follow-up: {row.id}",
                )
            )
    return issues


def _policy_issues(root: Path, scope: str, candidates: list[Candidate], rows: list[PolicyRow]) -> list[Issue]:
    applicable = {
        row.source_locator: row for row in rows if row.scope == scope and row.construct_ == "python-ast-candidate-set"
    }
    actual: dict[str, Counter[str]] = {}
    locations: dict[str, Candidate] = {}
    for candidate in candidates:
        actual.setdefault(candidate.path, Counter())[candidate.kind] += 1
        locations.setdefault(candidate.path, candidate)
    issues: list[Issue] = []
    for path, counts in sorted(actual.items()):
        row = applicable.get(path)
        location = locations[path]
        if row is None:
            issues.append(
                Issue(
                    path=path,
                    line=location.line,
                    column=location.column,
                    message="regex candidate is not registered in config/policy/regex-usage.json",
                )
            )
            continue
        expected = row.candidate_counts
        if dict(counts) != expected:
            issues.append(
                Issue(
                    path=path,
                    line=location.line,
                    column=location.column,
                    message=f"regex baseline drift for {row.id}: expected {expected}, found {dict(counts)}",
                )
            )
            continue
        if row.disposition == "migration-pending":
            issues.append(
                Issue(
                    path=path,
                    line=location.line,
                    column=location.column,
                    message=f"regex candidate remains migration-pending ({row.expiry_or_follow_up})",
                    severity="warning",
                )
            )
    for path, row in sorted(applicable.items()):
        if path not in actual:
            issues.append(Issue(path=path, line=None, column=None, message=f"stale regex usage row: {row.id}"))
    return issues


def run_check(root: Path = Path("."), scope: str = "backend", policy_path: Path | None = None) -> list[Issue]:
    resolved_root = root.resolve()
    resolved_policy = (policy_path or resolved_root / DEFAULT_POLICY_PATH).resolve()
    rows, issues = _load_policy(resolved_policy)
    if issues:
        return issues
    validation_issues = _validate_rows(resolved_root, rows, "python")
    if validation_issues:
        return validation_issues
    if scope == "non-production":
        candidates = [
            candidate
            for path in _python_files(resolved_root, scope)
            for candidate in _collect_file_candidates(resolved_root, path)
        ]
        return issues + [
            Issue(
                path=candidate.path,
                line=candidate.line,
                column=candidate.column,
                message=f"regex candidate in non-production code ({candidate.kind})",
                severity="error",
            )
            for candidate in candidates
            if not candidate.justified
        ]
    candidates = [
        candidate
        for path in _python_files(resolved_root, scope)
        for candidate in _collect_file_candidates(resolved_root, path)
    ]
    return issues + _policy_issues(resolved_root, scope, candidates, rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--scope", choices=("backend", "non-production"), default="backend")
    parser.add_argument("--policy-path", type=Path, default=None)
    args = parser.parse_args()
    issues = run_check(args.root, args.scope, args.policy_path)
    for issue in issues:
        severity = issue.severity.upper()
        location = f":{issue.line}:{issue.column}" if issue.line is not None and issue.column is not None else ""
        rich_console.print_plain(f"{severity}: {issue.path}{location}: {issue.message}")
    return int(any(issue.severity == "error" for issue in issues))


if __name__ == "__main__":
    sys.exit(main())
