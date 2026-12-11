"""Validate that registered exemption consumers use the shared adapters."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import cast

from filomesa.infrastructure.console import rich_console

MANIFEST = Path("config/lint/comment-exemption-owners.json")
INVENTORY = Path("config/lint/comment-exemption-migration-inventory.json")
PYTHON_ADAPTER = "scripts.packages.test_quality.exemption"
TYPESCRIPT_ADAPTER = "packages/test_quality/exemption"
ALLOWED_LITERAL_SOURCES = {
    MANIFEST,
    INVENTORY,
    Path("config/lint/comment-exemption-fixtures.json"),
    Path("scripts/packages/test_quality/exemption.py"),
    Path("scripts/packages/test_quality/exemption.ts"),
}
FORBIDDEN_CONSUMER_MARKERS = (
    "EXEMPTION_PATTERN",
    "COMMENT_PATTERN",
    "matchAll(",
    ".match(",
    "SingleLineCommentTrivia",
    "MultiLineCommentTrivia",
)


def _python_uses_adapter(source: str) -> bool:
    tree = ast.parse(source)
    return any(isinstance(node, ast.ImportFrom) and node.module == PYTHON_ADAPTER for node in ast.walk(tree))


def _load_json_object(root: Path, relative_path: Path) -> tuple[dict[str, object] | None, list[str]]:
    path = root / relative_path
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"COMMENTEXEMPT001: cannot load {relative_path}: {exc}"]
    if not isinstance(data, dict):
        return None, [f"COMMENTEXEMPT001: {relative_path} must be an object"]
    return cast(dict[str, object], data), []


def _manifest_rows(manifest: dict[str, object]) -> tuple[list[dict[str, object]], list[str]]:
    rows = manifest.get("consumers")
    if not isinstance(rows, list) or not rows:
        return [], ["COMMENTEXEMPT001: manifest consumers must be a non-empty list"]
    manifest_rows: list[dict[str, object]] = []
    issues: list[str] = []
    for row_value in cast(list[object], rows):
        if not isinstance(row_value, dict):
            issues.append("COMMENTEXEMPT001: manifest consumer must be an object")
            continue
        manifest_rows.append(cast(dict[str, object], row_value))
    return manifest_rows, issues


def _inventory_sources(inventory: dict[str, object]) -> tuple[set[str], list[str]]:
    sources = inventory.get("consumers")
    if not isinstance(sources, list) or not sources:
        return set(), ["COMMENTEXEMPT001: inventory consumers must be a non-empty list"]
    result: set[str] = set()
    issues: list[str] = []
    for source in cast(list[object], sources):
        if not isinstance(source, str) or source in result:
            issues.append(f"COMMENTEXEMPT001: duplicate or invalid inventory consumer {source!r}")
            continue
        result.add(source)
    return result, issues


def _iter_owned_sources(root: Path) -> list[Path]:
    source_roots = [root / "scripts" / "lint", root / "scripts" / "packages" / "test_quality"]
    paths: list[Path] = []
    for source_root in source_roots:
        if not source_root.is_dir():
            continue
        paths.extend(path for path in source_root.rglob("*") if path.suffix in {".py", ".ts"})
    return sorted(paths)


def _literal_scan_allowed(path: Path, consumer_paths: set[str]) -> bool:
    normalized = path.as_posix()
    return (
        path in ALLOWED_LITERAL_SOURCES
        or normalized in consumer_paths
        or normalized.endswith(".test.ts")
        or normalized.startswith("tests/")
    )


def _owned_directives(rows: list[dict[str, object]]) -> set[str]:
    directives: set[str] = set()
    for row in rows:
        values = row.get("directives")
        if isinstance(values, list):
            for value in cast(list[object], values):
                if isinstance(value, str):
                    directives.add(value)
    return directives


def _load_contract(root: Path) -> tuple[list[dict[str, object]], set[str], list[str]]:
    manifest, issues = _load_json_object(root, MANIFEST)
    inventory, inventory_load_issues = _load_json_object(root, INVENTORY)
    issues.extend(inventory_load_issues)
    if manifest is None or inventory is None:
        return [], set(), issues
    rows, row_issues = _manifest_rows(manifest)
    inventory_sources, inventory_issues = _inventory_sources(inventory)
    issues.extend(row_issues)
    issues.extend(inventory_issues)
    if issues:
        return [], set(), issues
    return rows, inventory_sources, []


def _source_set_issues(manifest_sources: set[str], inventory_sources: set[str]) -> list[str]:
    issues: list[str] = []
    missing_from_manifest = sorted(inventory_sources - manifest_sources)
    extra_manifest_sources = sorted(manifest_sources - inventory_sources)
    issues.extend(
        f"COMMENTEXEMPT003: inventory consumer missing from manifest: {source}" for source in missing_from_manifest
    )
    issues.extend(
        f"COMMENTEXEMPT003: manifest consumer missing from inventory: {source}" for source in extra_manifest_sources
    )
    return issues


def _consumer_issues(root: Path, rows: list[dict[str, object]]) -> list[str]:
    issues: list[str] = []
    seen: set[str] = set()
    for row in rows:
        source_path = cast(object, row.get("source"))
        language = cast(object, row.get("language"))
        if not isinstance(source_path, str) or source_path in seen:
            issues.append(f"COMMENTEXEMPT001: duplicate or invalid consumer {source_path!r}")
            continue
        seen.add(source_path)
        path = root / source_path
        if not path.is_file():
            issues.append(f"COMMENTEXEMPT001: registered consumer is missing: {source_path}")
            continue
        source = path.read_text(encoding="utf-8")
        for marker in FORBIDDEN_CONSUMER_MARKERS:
            if marker in source:
                issues.append(f"COMMENTEXEMPT004: {source_path} must not implement its own exemption parser")
                break
        if language == "python":
            if not _python_uses_adapter(source):
                issues.append(f"COMMENTEXEMPT002: {source_path} must import {PYTHON_ADAPTER}")
        elif language == "typescript":
            if TYPESCRIPT_ADAPTER not in source and 'from "./exemption"' not in source:
                issues.append(f"COMMENTEXEMPT002: {source_path} must import the shared TypeScript exemption adapter")
        else:
            issues.append(f"COMMENTEXEMPT001: {source_path} has unsupported language {language!r}")
    return issues


def _literal_ownership_issues(root: Path, rows: list[dict[str, object]], manifest_sources: set[str]) -> list[str]:
    issues: list[str] = []
    directives = _owned_directives(rows)
    for path in _iter_owned_sources(root):
        relative_path = path.relative_to(root)
        if _literal_scan_allowed(relative_path, manifest_sources):
            continue
        source = path.read_text(encoding="utf-8")
        for directive in directives:
            if f"lint: {directive}" in source or directive in source:
                issues.append(f"COMMENTEXEMPT005: {relative_path.as_posix()} contains unowned directive {directive}")
                break
    return issues


def run_check(root: Path = Path(".")) -> list[str]:
    rows, inventory_sources, issues = _load_contract(root)
    if issues:
        return issues
    manifest_sources = {cast(str, row.get("source")) for row in rows if isinstance(row.get("source"), str)}
    issues.extend(_source_set_issues(manifest_sources, inventory_sources))
    issues.extend(_consumer_issues(root, rows))
    issues.extend(_literal_ownership_issues(root, rows, manifest_sources))
    return issues


def main() -> int:
    issues = run_check()
    for issue in issues:
        rich_console.print_plain(issue)
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
