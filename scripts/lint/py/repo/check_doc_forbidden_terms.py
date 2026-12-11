#!/usr/bin/env python3
"""Reject renamed legacy identifiers in documentation."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class ForbiddenTermConfigEntry(BaseModel):
    """One renamed identifier that must not appear in selected docs."""

    model_config = ConfigDict(extra="forbid")

    term: str = Field(min_length=1)
    replacement: str = Field(min_length=1)
    paths: list[str] = Field(min_length=1)
    reason: str = Field(min_length=1)


class ForbiddenTermsConfig(BaseModel):
    """Configuration for renamed identifier checks in docs."""

    model_config = ConfigDict(extra="forbid")

    terms: list[ForbiddenTermConfigEntry]


class ForbiddenTermIssue(BaseModel, frozen=True):
    """A forbidden renamed identifier was found in docs."""

    source: Path
    line: int
    term: str
    replacement: str
    reason: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Reject renamed legacy identifiers in documentation.")
    parser.add_argument("--doc-root", type=Path, required=True, help="Path to the documentation root directory.")
    parser.add_argument("--config", type=Path, required=True, help="Path to config/policy/doc-forbidden-terms.json.")
    return parser.parse_args()


def load_forbidden_terms_config(path: Path) -> ForbiddenTermsConfig:
    """Load and validate renamed identifier blocklist configuration."""
    return ForbiddenTermsConfig.model_validate_json(path.read_text(encoding="utf-8"))


def path_matches_config(relative_path: str, configured_path: str) -> bool:
    normalized = configured_path.strip().lstrip("./").rstrip("/")
    if normalized.endswith(".md"):
        return relative_path == normalized
    return relative_path == normalized or relative_path.startswith(f"{normalized}/")


def term_pattern(term: str) -> re.Pattern[str]:
    # regex: justified - escapes the literal term before embedding it in the generated pattern
    escaped = re.escape(term)
    # regex: justified - detects whether the term is a plain word so it can be wrapped in word boundaries
    if re.match(r"^\w+$", term):
        # regex: justified - word-boundary matching so forbidden identifiers are not flagged inside larger words
        return re.compile(rf"\b{escaped}\b")
    # regex: justified - falls back to a literal, unanchored match for non-word forbidden terms
    return re.compile(escaped)


def matching_entries(
    relative_path: str, compiled_terms: list[tuple[ForbiddenTermConfigEntry, re.Pattern[str]]]
) -> list[tuple[ForbiddenTermConfigEntry, re.Pattern[str]]]:
    return [
        (entry, pattern)
        for entry, pattern in compiled_terms
        if any(path_matches_config(relative_path, configured_path) for configured_path in entry.paths)
    ]


def collect_forbidden_term_issues(
    doc_root: Path, repo_root: Path, config: ForbiddenTermsConfig
) -> list[ForbiddenTermIssue]:
    """Return renamed identifiers that appear in configured documentation paths."""
    issues: list[ForbiddenTermIssue] = []
    compiled_terms = [(entry, term_pattern(entry.term)) for entry in config.terms]
    for source in sorted(doc_root.rglob("*.md")):
        relative_path = source.relative_to(repo_root).as_posix()
        entries = matching_entries(relative_path, compiled_terms)
        if entries:
            issues.extend(collect_file_issues(source, entries))
    return issues


def collect_file_issues(
    source: Path, entries: list[tuple[ForbiddenTermConfigEntry, re.Pattern[str]]]
) -> list[ForbiddenTermIssue]:
    issues: list[ForbiddenTermIssue] = []
    for line_number, line in enumerate(source.read_text(encoding="utf-8").splitlines(), start=1):
        for entry, pattern in entries:
            if pattern.search(line):
                issues.append(
                    ForbiddenTermIssue(
                        source=source,
                        line=line_number,
                        term=entry.term,
                        replacement=entry.replacement,
                        reason=entry.reason,
                    )
                )
    return issues


def print_issues(issues: list[ForbiddenTermIssue], repo_root: Path) -> None:
    print("Documentation contains renamed legacy identifiers:", file=sys.stderr)
    for issue in issues:
        source = issue.source.relative_to(repo_root).as_posix()
        print(
            f"  - {source}:{issue.line}: {issue.term} -> {issue.replacement} ({issue.reason})",
            file=sys.stderr,
        )


def run_check(doc_root: Path, repo_root: Path, config: ForbiddenTermsConfig) -> list[ForbiddenTermIssue]:
    return collect_forbidden_term_issues(doc_root, repo_root, config)


def main() -> int:
    args = parse_args()
    doc_root: Path = args.doc_root.resolve()
    repo_root = doc_root.parent
    if not doc_root.is_dir():
        print(f"Documentation root not found: {doc_root}", file=sys.stderr)
        return 1
    try:
        config = load_forbidden_terms_config(args.config.resolve())
    except (OSError, ValueError) as error:
        print(f"Failed to load forbidden terms config: {error}", file=sys.stderr)
        return 1
    issues = run_check(doc_root, repo_root, config)
    if issues:
        print_issues(issues, repo_root)
        return 1
    print("No renamed legacy identifiers found in documentation.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
