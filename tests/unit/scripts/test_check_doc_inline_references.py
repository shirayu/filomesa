"""Tests for docs inline-code references to docs markdown files."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from scripts.lint.py.repo import check_doc_links
from scripts.packages import doc_inline_references


def _run_main(doc_root: Path, readme: Path, repo_root: Path) -> int:
    argv = ["check_doc_links", "--doc-root", str(doc_root), "--readme", str(readme), "--repo-root", str(repo_root)]
    original = sys.argv
    sys.argv = argv
    try:
        return check_doc_links.main()
    finally:
        sys.argv = original


def _write_inline_reference_docs(repo_root: Path, source_text: str) -> tuple[Path, Path]:
    doc_root = repo_root / "docs"
    (doc_root / "nested").mkdir(parents=True)
    (doc_root / "target.md").write_text("## Heading\n", encoding="utf-8")
    (doc_root / "nested" / "sibling.md").write_text("# sibling\n", encoding="utf-8")
    (repo_root / "AGENTS.md").write_text("# agents\n", encoding="utf-8")
    source = doc_root / "nested" / "guide.md"
    source.write_text(source_text, encoding="utf-8")
    return doc_root, source


@pytest.mark.parametrize(
    ("span", "expected_target"),
    [
        ("docs/target.md", "docs/target.md"),
        ("docs/target.md#heading", "docs/target.md#heading"),
        ("sibling.md", "sibling.md"),
        ("../target.md", "../target.md"),
    ],
)
def test_collect_inline_doc_reference_issues_reports_doc_references(
    tmp_path: Path, span: str, expected_target: str
) -> None:
    doc_root, source = _write_inline_reference_docs(tmp_path, f"See `{span}` for details.\n")

    issues = doc_inline_references.collect_inline_doc_reference_issues(doc_root, tmp_path)

    assert issues == [doc_inline_references.InlineDocReferenceIssue(source=source, line=1, target=expected_target)]


def test_collect_inline_doc_reference_issues_ignores_non_doc_spans(tmp_path: Path) -> None:
    doc_root, _ = _write_inline_reference_docs(
        tmp_path,
        "\n".join(
            [
                "Edit `AGENTS.md` instead.",
                "Missing `docs/absent.md` is a path-check concern.",
                "Pattern `docs/*.md` and command `rg x docs/target.md`.",
                "Link [Target](../target.md#heading) is fine.",
                "Code label [`sibling.md`](sibling.md) is already a link.",
                "",
            ]
        ),
    )

    issues = doc_inline_references.collect_inline_doc_reference_issues(doc_root, tmp_path)

    assert issues == []


def test_collect_inline_doc_reference_issues_ignores_fenced_code_blocks(tmp_path: Path) -> None:
    doc_root, _ = _write_inline_reference_docs(tmp_path, "```md\nSee `docs/target.md`\n```\n")

    assert doc_inline_references.collect_inline_doc_reference_issues(doc_root, tmp_path) == []


def test_collect_inline_doc_reference_issues_tracks_backtick_fence_length(tmp_path: Path) -> None:
    source_text = "\n".join(
        [
            "````md",
            "```",
            "See `docs/target.md` inside the code block.",
            "````",
            "See `docs/target.md` after the code block.",
            "",
        ]
    )
    doc_root, source = _write_inline_reference_docs(tmp_path, source_text)

    issues = doc_inline_references.collect_inline_doc_reference_issues(doc_root, tmp_path)

    assert issues == [doc_inline_references.InlineDocReferenceIssue(source=source, line=5, target="docs/target.md")]


def test_collect_inline_doc_reference_issues_tracks_fence_character(tmp_path: Path) -> None:
    source_text = "\n".join(
        [
            "~~~~md",
            "~~~",
            "```",
            "See `docs/target.md` inside the code block.",
            "~~~~",
            "See `docs/target.md` after the code block.",
            "",
        ]
    )
    doc_root, source = _write_inline_reference_docs(tmp_path, source_text)

    issues = doc_inline_references.collect_inline_doc_reference_issues(doc_root, tmp_path)

    assert issues == [doc_inline_references.InlineDocReferenceIssue(source=source, line=6, target="docs/target.md")]


def test_main_reports_inline_doc_references(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc_root, _ = _write_inline_reference_docs(tmp_path, "See `docs/target.md#heading`.\n")
    readme = doc_root / "README.md"
    readme.write_text("[a](target.md)\n[b](nested/sibling.md)\n[c](nested/guide.md)\n", encoding="utf-8")

    result = _run_main(doc_root, readme, tmp_path)
    err = capsys.readouterr().err

    assert result == 1
    assert "docs/nested/guide.md:1: docs/target.md#heading" in err
