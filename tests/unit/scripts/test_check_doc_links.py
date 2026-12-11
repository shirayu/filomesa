"""Tests for scripts.check_doc_links."""

from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path

import pytest

from scripts.lint.py.repo import check_doc_links


def write_files(base: Path, relative_paths: Iterable[str]) -> None:
    """Helper to create markdown files below docs/."""
    for rel_path in relative_paths:
        full_path = base / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text("# sample", encoding="utf-8")


def test_collect_markdown_files_excludes_readme(tmp_path: Path) -> None:
    doc_root = tmp_path / "doc"
    doc_root.mkdir()
    readme = doc_root / "README.md"
    readme.write_text("# Documentation", encoding="utf-8")
    write_files(
        doc_root,
        [
            "backend/architecture/overview.md",
            "frontend/testing.md",
        ],
    )

    result = check_doc_links.collect_markdown_files(doc_root, readme)

    assert result == {
        "backend/architecture/overview.md",
        "frontend/testing.md",
    }


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("backend/overview.md", "backend/overview.md"),
        ("./frontend/testing.md#section", "frontend/testing.md"),
        ("docs/cross-cutting/auth.md", "cross-cutting/auth.md"),
        ("../README.md", None),
        ("/abs/path.md", None),
        ("https://example.com/doc.md", None),
        ("backend/notes.txt", None),
        ("#anchor", None),
    ],
)
def test_normalize_link_target(raw: str, expected: str | None) -> None:
    assert check_doc_links.normalize_link_target(raw) == expected


def test_collect_readme_links_filters_non_doc_links(tmp_path: Path) -> None:
    doc_root = tmp_path / "doc"
    doc_root.mkdir()
    readme = doc_root / "README.md"
    readme.write_text(
        """
        [Backend](backend/architecture/overview.md)
        [Frontend](./frontend/testing.md#tips)
        [External](https://example.com)
        """,
        encoding="utf-8",
    )

    links = check_doc_links.collect_readme_links(readme)

    assert links == {
        "backend/architecture/overview.md",
        "frontend/testing.md",
    }


def test_collect_local_link_issues_reports_missing_file(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    doc_root.mkdir()
    source = doc_root / "guide.md"
    source.write_text("[Missing](missing.md)\n", encoding="utf-8")

    issues = check_doc_links.collect_local_link_issues(doc_root, repo_root)

    assert issues == [
        check_doc_links.LinkIssue(
            source=source,
            line=1,
            target="missing.md",
            reason="target does not exist",
        )
    ]


def test_collect_local_link_issues_reports_missing_anchor(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    doc_root.mkdir()
    source = doc_root / "guide.md"
    target = doc_root / "target.md"
    source.write_text("[Target](target.md#missing)\n", encoding="utf-8")
    target.write_text("## Existing Heading\n", encoding="utf-8")

    issues = check_doc_links.collect_local_link_issues(doc_root, repo_root)

    assert issues == [
        check_doc_links.LinkIssue(
            source=source,
            line=1,
            target="target.md#missing",
            reason="anchor does not exist",
        )
    ]


def test_collect_local_link_issues_accepts_relative_paths_and_anchors(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    nested = doc_root / "nested"
    nested.mkdir(parents=True)
    source = nested / "guide.md"
    target = doc_root / "target.md"
    source.write_text(
        """
        [Target](../target.md#existing-heading)
        [External](https://example.com/missing.md)
        """,
        encoding="utf-8",
    )
    target.write_text("## Existing Heading\n", encoding="utf-8")

    issues = check_doc_links.collect_local_link_issues(doc_root, repo_root)

    assert issues == []


def test_collect_repo_path_issues_accepts_existing_paths(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    doc_root.mkdir()
    (repo_root / "scripts").mkdir()
    script_path = repo_root / "scripts" / "lint" / "py" / "repo" / "check_doc_links.py"
    script_path.parent.mkdir(parents=True)
    script_path.write_text("# script", encoding="utf-8")
    source = doc_root / "guide.md"
    source.write_text("Use `scripts/lint/py/repo/check_doc_links.py` for docs checks.\n", encoding="utf-8")

    issues = check_doc_links.collect_repo_path_issues(doc_root, repo_root)

    assert issues == []


def test_collect_repo_path_issues_reports_missing_path(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    doc_root.mkdir()
    source = doc_root / "guide.md"
    source.write_text("Use `frontend/src/missing/file.ts` for setup.\n", encoding="utf-8")

    issues = check_doc_links.collect_repo_path_issues(doc_root, repo_root)

    assert issues == [
        check_doc_links.RepoPathIssue(
            source=source,
            line=1,
            target="frontend/src/missing/file.ts",
            reason="path does not exist",
        )
    ]


def test_collect_repo_path_issues_accepts_exempt_missing_path(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    doc_root.mkdir()
    source = doc_root / "guide.md"
    source.write_text(
        "`config/planned.json` <!-- lint: doc-path-ok - planned generated artifact -->\n",
        encoding="utf-8",
    )

    issues = check_doc_links.collect_repo_path_issues(doc_root, repo_root)

    assert issues == []


def test_collect_repo_path_issues_ignores_patterns_and_non_repo_paths(tmp_path: Path) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "docs"
    doc_root.mkdir()
    source = doc_root / "guide.md"
    source.write_text(
        """
        Use `frontend/src/**/*.test.tsx` for a glob example.
        Feature-local paths like `features/chat/messages/` are not repo-relative.
        """,
        encoding="utf-8",
    )

    issues = check_doc_links.collect_repo_path_issues(doc_root, repo_root)

    assert issues == []


def test_collect_line_number_reference_issues_reports_code_references(tmp_path: Path) -> None:
    doc_root = tmp_path / "docs"
    doc_root.mkdir()
    source = doc_root / "guide.md"
    source.write_text(
        """
        See `filomesa/infrastructure/database/model_utils.py:42`.
        Also check `frontend/src/features/chat/useChat.ts:13`.
        And `frontend/src/App.tsx:7`.
        """,
        encoding="utf-8",
    )

    issues = check_doc_links.collect_line_number_reference_issues(doc_root)

    assert issues == [
        check_doc_links.LineNumberReferenceIssue(
            source=source,
            line=2,
            reference="filomesa/infrastructure/database/model_utils.py:42",
        ),
        check_doc_links.LineNumberReferenceIssue(
            source=source,
            line=3,
            reference="frontend/src/features/chat/useChat.ts:13",
        ),
        check_doc_links.LineNumberReferenceIssue(
            source=source,
            line=4,
            reference="frontend/src/App.tsx:7",
        ),
    ]


def test_collect_line_number_reference_issues_ignores_external_urls(tmp_path: Path) -> None:
    doc_root = tmp_path / "docs"
    doc_root.mkdir()
    source = doc_root / "guide.md"
    source.write_text(
        """
        [External](https://example.com/source.py:123)
        Fetch http://localhost:8000/assets/app.ts:200 during manual checks.
        """,
        encoding="utf-8",
    )

    issues = check_doc_links.collect_line_number_reference_issues(doc_root)

    assert issues == []


def run_main(
    doc_root: Path,
    readme: Path,
    repo_root: Path | None = None,
    checks: list[str] | None = None,
) -> int:
    argv = [
        "check_doc_links",
        "--doc-root",
        str(doc_root),
        "--readme",
        str(readme),
    ]
    if repo_root is not None:
        argv += ["--repo-root", str(repo_root)]
    for check in checks or []:
        argv += ["--check", check]
    original = sys.argv
    sys.argv = argv
    try:
        return check_doc_links.main()
    finally:
        sys.argv = original


def test_main_success(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc_root = tmp_path / "doc"
    doc_root.mkdir()
    readme = doc_root / "README.md"
    write_files(
        doc_root,
        [
            "backend/architecture/overview.md",
            "frontend/testing.md",
        ],
    )
    readme.write_text(
        """
        [Backend](backend/architecture/overview.md)
        [Frontend](frontend/testing.md)
        """,
        encoding="utf-8",
    )

    result = run_main(doc_root, readme)
    out = capsys.readouterr().out

    assert result == 0
    assert "Documentation checks passed" in out


def test_main_reports_missing_and_extra(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc_root = tmp_path / "doc"
    doc_root.mkdir()
    readme = doc_root / "README.md"
    write_files(
        doc_root,
        [
            "backend/architecture/overview.md",
            "frontend/testing.md",
        ],
    )
    readme.write_text(
        """
        [Backend](backend/architecture/overview.md)
        [Ghost](missing/file.md)
        """,
        encoding="utf-8",
    )

    result = run_main(doc_root, readme)
    captured = capsys.readouterr()

    assert result == 1
    assert "missing links" in captured.err
    assert "references files that do not exist" in captured.err


def test_main_reports_line_number_references(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc_root = tmp_path / "doc"
    doc_root.mkdir()
    readme = doc_root / "README.md"
    readme.write_text("[Guide](guide.md)", encoding="utf-8")
    (doc_root / "guide.md").write_text("See `scripts/lint/py/repo/check_doc_links.py:12`.\n", encoding="utf-8")

    result = run_main(doc_root, readme)
    captured = capsys.readouterr()

    assert result == 1
    assert "line-numbered code references" in captured.err
    assert "scripts/lint/py/repo/check_doc_links.py:12" in captured.err
    assert "function/class names" in captured.err


def test_main_doc_root_not_found(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc_root = tmp_path / "nonexistent_doc"
    readme = tmp_path / "README.md"
    readme.write_text("# README", encoding="utf-8")

    result = run_main(doc_root, readme)
    captured = capsys.readouterr()

    assert result == 1
    assert "Documentation root not found" in captured.err


def test_main_repo_root_resolves_paths_outside_doc_root_parent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "containers" / "dev"
    doc_root.mkdir(parents=True)
    (repo_root / "scripts").mkdir()
    (repo_root / "scripts" / "marker.py").write_text("# marker", encoding="utf-8")
    readme = doc_root / "README.md"
    readme.write_text("Use `scripts/marker.py` for setup.\n", encoding="utf-8")

    result = run_main(doc_root, readme, repo_root=repo_root, checks=["paths"])
    out = capsys.readouterr().out

    assert result == 0
    assert "Documentation checks passed" in out


def test_main_default_repo_root_reports_missing_path_when_unset(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo_root = tmp_path
    doc_root = repo_root / "containers" / "dev"
    doc_root.mkdir(parents=True)
    (repo_root / "scripts").mkdir()
    (repo_root / "scripts" / "marker.py").write_text("# marker", encoding="utf-8")
    readme = doc_root / "README.md"
    readme.write_text("Use `scripts/marker.py` for setup.\n", encoding="utf-8")

    result = run_main(doc_root, readme, checks=["paths"])
    captured = capsys.readouterr()

    assert result == 1
    assert "Repository-relative paths in docs do not exist" in captured.err


def test_main_readme_not_found(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc_root = tmp_path / "doc"
    doc_root.mkdir()
    readme = tmp_path / "nonexistent_README.md"

    result = run_main(doc_root, readme)
    captured = capsys.readouterr()

    assert result == 1
    assert "README file not found" in captured.err


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("section.md#anchor-only-after-strip", "section.md"),
        ("./nested/../file.md", None),
        ("docs/sub/page.md", "sub/page.md"),
    ],
)
def test_normalize_link_target_additional(raw: str, expected: str | None) -> None:
    assert check_doc_links.normalize_link_target(raw) == expected


def test_normalize_link_target_empty_after_anchor_strip() -> None:
    result = check_doc_links.normalize_link_target("#")
    assert result is None


def test_normalize_link_target_dotslash_only_after_strip() -> None:
    result = check_doc_links.normalize_link_target("./.md")
    assert result == ".md"
