"""Tests for scripts.check_doc_forbidden_terms."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from scripts.lint.py.repo import check_doc_forbidden_terms


def entry(
    *,
    term: str = "chat_id",
    replacement: str = "session_id",
    paths: list[str] | None = None,
    reason: str = "renamed persisted identifier",
) -> check_doc_forbidden_terms.ForbiddenTermConfigEntry:
    return check_doc_forbidden_terms.ForbiddenTermConfigEntry(
        term=term,
        replacement=replacement,
        paths=paths or ["docs/workflow/"],
        reason=reason,
    )


def test_collect_forbidden_term_issues_reports_configured_terms(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    target_dir = doc_root / "workflow" / "json-contract"
    target_dir.mkdir(parents=True)
    source = target_dir / "execution-history.md"
    source.write_text("Do not document `chat_id` as a persisted field.\n", encoding="utf-8")
    config = check_doc_forbidden_terms.ForbiddenTermsConfig(terms=[entry(paths=["docs/workflow/json-contract/"])])

    issues = check_doc_forbidden_terms.collect_forbidden_term_issues(doc_root, repo_root, config)

    assert issues == [
        check_doc_forbidden_terms.ForbiddenTermIssue(
            source=source,
            line=1,
            term="chat_id",
            replacement="session_id",
            reason="renamed persisted identifier",
        )
    ]


def test_collect_forbidden_term_issues_ignores_unconfigured_paths(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    target_dir = doc_root / "notes"
    target_dir.mkdir(parents=True)
    (target_dir / "legacy.md").write_text("Historical note: `chat_id` existed before rename.\n", encoding="utf-8")
    config = check_doc_forbidden_terms.ForbiddenTermsConfig(terms=[entry(paths=["docs/workflow/"])])

    issues = check_doc_forbidden_terms.collect_forbidden_term_issues(doc_root, repo_root, config)

    assert issues == []


def test_collect_forbidden_term_issues_matches_directory_without_trailing_slash(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    target_dir = doc_root / "workflow" / "json-contract"
    target_dir.mkdir(parents=True)
    source = target_dir / "execution-history.md"
    source.write_text("Do not document `chat_id` as a persisted field.\n", encoding="utf-8")
    config = check_doc_forbidden_terms.ForbiddenTermsConfig(terms=[entry(paths=["docs/workflow"])])

    issues = check_doc_forbidden_terms.collect_forbidden_term_issues(doc_root, repo_root, config)

    assert [issue.source for issue in issues] == [source]


def test_collect_forbidden_term_issues_does_not_match_directory_prefix(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    target_dir = doc_root / "workflow-extra"
    target_dir.mkdir(parents=True)
    (target_dir / "legacy.md").write_text("Legacy `chat_id`.\n", encoding="utf-8")
    config = check_doc_forbidden_terms.ForbiddenTermsConfig(terms=[entry(paths=["docs/workflow"])])

    issues = check_doc_forbidden_terms.collect_forbidden_term_issues(doc_root, repo_root, config)

    assert issues == []


def test_collect_forbidden_term_issues_uses_word_boundaries(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    doc_root.mkdir()
    source = doc_root / "guide.md"
    source.write_text("`chat_identifier` is not `chat_id`.\n", encoding="utf-8")
    config = check_doc_forbidden_terms.ForbiddenTermsConfig(terms=[entry(paths=["docs/guide.md"])])

    issues = check_doc_forbidden_terms.collect_forbidden_term_issues(doc_root, repo_root, config)

    assert len(issues) == 1
    assert issues[0].line == 1


def test_collect_forbidden_term_issues_supports_multiple_entries(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    doc_root.mkdir()
    source = doc_root / "database.md"
    source.write_text("Old names: chat_id and workflowRunId.\n", encoding="utf-8")
    config = check_doc_forbidden_terms.ForbiddenTermsConfig(
        terms=[
            entry(paths=["docs/database.md"]),
            entry(
                term="workflowRunId",
                replacement="runId",
                paths=["docs/database.md"],
                reason="renamed API field",
            ),
        ]
    )

    issues = check_doc_forbidden_terms.collect_forbidden_term_issues(doc_root, repo_root, config)

    assert [issue.term for issue in issues] == ["chat_id", "workflowRunId"]
    assert [issue.replacement for issue in issues] == ["session_id", "runId"]


def run_main(doc_root: Path, config_path: Path) -> int:
    argv = [
        "check_doc_forbidden_terms",
        "--doc-root",
        str(doc_root),
        "--config",
        str(config_path),
    ]
    original = sys.argv
    sys.argv = argv
    try:
        return check_doc_forbidden_terms.main()
    finally:
        sys.argv = original


def test_main_reports_replacement(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    doc_root.mkdir()
    (doc_root / "database.md").write_text("Legacy `chat_id`.\n", encoding="utf-8")
    config_path = repo_root / "config.json"
    config_path.write_text(
        """
        {
          "terms": [
            {
              "term": "chat_id",
              "replacement": "session_id",
              "paths": ["docs/database.md"],
              "reason": "renamed persisted identifier"
            }
          ]
        }
        """,
        encoding="utf-8",
    )

    result = run_main(doc_root, config_path)
    captured = capsys.readouterr()

    assert result == 1
    assert "chat_id -> session_id" in captured.err
    assert "renamed persisted identifier" in captured.err
