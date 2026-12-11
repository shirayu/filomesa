#!/usr/bin/env python3
"""Verify docs index coverage and local links."""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel

from scripts.packages.doc_inline_references import InlineDocReferenceIssue, collect_inline_doc_reference_issues

DEFAULT_CHECKS = ("index", "links")
REPO_PATH_PREFIXES = (
    "filomesa",
    "frontend/src",
    "scripts",
    "config",
    "tests",
    "containers",
    "taskfiles",
    "examples",
)
# regex: justified - matches a repo-relative path token starting with a known top-level directory prefix
REPO_PATH_PATTERN = re.compile(
    rf"(?<![\w./-])({'|'.join(re.escape(prefix) for prefix in REPO_PATH_PREFIXES)})/[^\s`'\"<>)\],;:]+"
)
# regex: justified - detects the doc-path-ok exemption annotation with its required reason text
DOC_PATH_OK_PATTERN = re.compile(r"lint:\s*doc-path-ok\s*-\s*\S+")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ensure docs/README.md links cover all markdown files.")
    parser.add_argument(
        "--doc-root",
        type=Path,
        required=True,
        help="Path to the documentation root directory (docs/).",
    )
    parser.add_argument(
        "--readme",
        type=Path,
        required=True,
        help="Path to docs/README.md.",
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Path to the repository root, for resolving repo-relative paths. Defaults to the doc root's parent.",
    )
    parser.add_argument(
        "--check",
        action="append",
        choices=("index", "links", "paths"),
        default=None,
        help="Check to run. Defaults to index and links. Repeat to run multiple checks.",
    )
    return parser.parse_args()


class LinkIssue(BaseModel, frozen=True):
    """Broken local markdown link."""

    source: Path
    line: int
    target: str
    reason: str


class RepoPathIssue(BaseModel, frozen=True):
    """Missing repository-relative path referenced from documentation."""

    source: Path
    line: int
    target: str
    reason: str


class LineNumberReferenceIssue(BaseModel, frozen=True):
    """Line-numbered code reference in docs."""

    source: Path
    line: int
    reference: str


# regex: justified - detects forbidden line-numbered file references like path/to/file.py:123 in docs
LINE_NUMBER_REFERENCE_PATTERN = re.compile(r"(?<![\w/.-])[\w./-]+\.(?:py|ts|tsx):[0-9]+\b")
# regex: justified - identifies external URLs so line-number references inside them are not flagged
URL_PATTERN = re.compile(r"\b(?:https?|ftp)://[^\s)>\]]+")


def collect_markdown_files(doc_root: Path, readme: Path) -> set[str]:
    """Return relative POSIX paths of markdown files under docs/, excluding README."""
    expected: set[str] = set()
    for path in doc_root.rglob("*.md"):
        if path.resolve() == readme.resolve():
            continue
        expected.add(path.relative_to(doc_root).as_posix())
    return expected


def normalize_link_target(target: str) -> str | None:
    """Normalize markdown link target to doc-relative path when applicable."""
    if not target or target.startswith(("http://", "https://", "mailto:", "#")):
        return None
    # Strip anchors/fragments.
    if "#" in target:
        target = target.split("#", 1)[0]
    target = target.strip()
    if not target:
        return None
    if target.startswith("/"):
        return None
    if target.startswith("../"):
        return None
    while target.startswith("./"):
        target = target[2:]
    if not target.endswith(".md"):
        return None
    if not target:
        return None
    path = Path(target)
    if path.is_absolute() or ".." in path.parts:
        return None
    # Drop leading "docs" so README can use either relative or docs-prefixed links.
    if path.parts and path.parts[0] == "docs":
        path = Path(*path.parts[1:])
    return path.as_posix()


def collect_readme_links(readme: Path) -> set[str]:
    """Extract markdown links from README and normalize them to doc-relative paths."""
    content = readme.read_text(encoding="utf-8")
    # regex: justified - extracts the link target from a markdown [text](target) link
    pattern = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    found: set[str] = set()
    for match in pattern.finditer(content):
        target = match.group(1).strip()
        normalized = normalize_link_target(target)
        if normalized:
            found.add(normalized)
    return found


def extract_link_target(raw_target: str) -> str:
    """Return the actual URL/path from a markdown link target, without title text."""
    target = raw_target.strip()
    if target.startswith("<"):
        end = target.find(">")
        if end != -1:
            return target[1:end].strip()
    return target.split(maxsplit=1)[0] if target else target


def is_external_link(target: str) -> bool:
    """Return whether a link target is outside the repository."""
    return target.startswith(
        (
            "http://",
            "https://",
            "mailto:",
            "tel:",
            "ftp://",
            "app://",
        )
    )


def slugify_heading(heading: str) -> str:
    """Build a GitHub-style heading slug for the subset used in project docs."""
    # regex: justified - strips inline code backticks while keeping their contents for the heading slug
    text = re.sub(r"`([^`]*)`", r"\1", heading)
    # regex: justified - strips inline HTML tags from the heading before slugifying
    text = re.sub(r"<[^>]+>", "", text)
    text = text.strip().lower()
    # regex: justified - drops punctuation that GitHub-style heading slugs omit
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    # regex: justified - collapses whitespace runs into the single hyphen GitHub uses in heading slugs
    text = re.sub(r"\s+", "-", text)
    return text


def collect_markdown_anchors(path: Path) -> set[str]:
    """Collect generated heading anchors and explicit HTML id anchors from a markdown file."""
    content = path.read_text(encoding="utf-8")
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    # regex: justified - matches markdown ATX headings (# through ######) to derive their generated anchors
    for match in re.finditer(r"^(#{1,6})\s+(.+?)\s*$", content, flags=re.MULTILINE):
        base = slugify_heading(match.group(2))
        count = seen.get(base, 0)
        anchors.add(base if count == 0 else f"{base}-{count}")
        seen[base] = count + 1
    # regex: justified - matches explicit HTML anchor ids embedded in markdown for cross-referencing
    for match in re.finditer(r"<a\s+[^>]*\bid=[\"']([^\"']+)[\"']", content):
        anchors.add(match.group(1))
    return anchors


def iter_markdown_links(path: Path) -> Iterable[tuple[int, str]]:
    """Yield non-image markdown links from a file."""
    # regex: justified - matches markdown links while excluding image embeds (which start with "!")
    pattern = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        for match in pattern.finditer(line):
            yield line_number, extract_link_target(match.group(1))


def resolve_local_link(source: Path, target_path: str, repo_root: Path) -> Path:
    """Resolve a local link target from a source markdown file."""
    if target_path.startswith("/"):
        return (repo_root / target_path.lstrip("/")).resolve()
    return (source.parent / target_path).resolve()


def collect_local_link_issues(doc_root: Path, repo_root: Path) -> list[LinkIssue]:
    """Return broken local links in markdown files under docs/."""
    issues: list[LinkIssue] = []
    anchor_cache: dict[Path, set[str]] = {}
    for source in sorted(doc_root.rglob("*.md")):
        for line, target in iter_markdown_links(source):
            if not target or is_external_link(target):
                continue
            target_path, separator, fragment = target.partition("#")
            resolved = source.resolve() if not target_path else resolve_local_link(source, target_path, repo_root)
            if target_path and not resolved.exists():
                issues.append(LinkIssue(source=source, line=line, target=target, reason="target does not exist"))
                continue
            if separator and resolved.suffix == ".md":
                anchors = anchor_cache.setdefault(resolved, collect_markdown_anchors(resolved))
                if fragment and fragment not in anchors:
                    issues.append(LinkIssue(source=source, line=line, target=target, reason="anchor does not exist"))
    return issues


def iter_inline_code_spans(path: Path) -> Iterable[tuple[int, str]]:
    """Yield inline markdown code spans from a file."""
    # regex: justified - matches single-backtick inline code spans while excluding fenced code blocks
    pattern = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        for match in pattern.finditer(line):
            yield line_number, match.group(1)


def has_doc_path_ok_annotation(line: str) -> bool:
    """Return whether a line carries a repo doc path lint exemption with a reason."""
    return bool(DOC_PATH_OK_PATTERN.search(line))


def should_skip_repo_path_token(token: str) -> bool:
    """Return whether the token is a pattern or non-literal path expression."""
    return any(character in token for character in "*?[]{}")


def collect_repo_path_issues(doc_root: Path, repo_root: Path) -> list[RepoPathIssue]:
    """Return missing repository-relative paths referenced in inline code spans."""
    issues: list[RepoPathIssue] = []
    for source in sorted(doc_root.rglob("*.md")):
        lines = source.read_text(encoding="utf-8").splitlines()
        for line_number, code_span in iter_inline_code_spans(source):
            if has_doc_path_ok_annotation(lines[line_number - 1]):
                continue
            for match in REPO_PATH_PATTERN.finditer(code_span):
                target = match.group(0).rstrip(".,")
                if should_skip_repo_path_token(target):
                    continue
                if not (repo_root / target).exists():
                    issues.append(
                        RepoPathIssue(
                            source=source,
                            line=line_number,
                            target=target,
                            reason="path does not exist",
                        )
                    )
    return issues


def _is_inside_span(index: int, spans: list[tuple[int, int]]) -> bool:
    return any(start <= index < end for start, end in spans)


def collect_line_number_reference_issues(doc_root: Path) -> list[LineNumberReferenceIssue]:
    """Return docs references like path/to/file.py:123, excluding external URLs."""
    issues: list[LineNumberReferenceIssue] = []
    for source in sorted(doc_root.rglob("*.md")):
        for line_number, line in enumerate(source.read_text(encoding="utf-8").splitlines(), start=1):
            external_url_spans = [match.span() for match in URL_PATTERN.finditer(line)]
            for match in LINE_NUMBER_REFERENCE_PATTERN.finditer(line):
                if _is_inside_span(match.start(), external_url_spans):
                    continue
                issues.append(
                    LineNumberReferenceIssue(
                        source=source,
                        line=line_number,
                        reference=match.group(0),
                    )
                )
    return issues


def run_check(
    doc_root: Path,
    readme: Path,
    repo_root: Path,
    checks: set[str],
) -> tuple[
    list[str],
    list[str],
    list[LinkIssue],
    list[LineNumberReferenceIssue],
    list[RepoPathIssue],
    list[InlineDocReferenceIssue],
]:
    expected_files: set[str] = collect_markdown_files(doc_root, readme) if "index" in checks else set()
    readme_links: set[str] = collect_readme_links(readme) if "index" in checks else set()

    missing = sorted(expected_files - readme_links)
    extra = sorted(readme_links - expected_files)
    link_issues = collect_local_link_issues(doc_root, repo_root) if "links" in checks else []
    line_reference_issues = collect_line_number_reference_issues(doc_root) if "links" in checks else []
    repo_path_issues = collect_repo_path_issues(doc_root, repo_root) if "paths" in checks else []

    inline_reference_issues = collect_inline_doc_reference_issues(doc_root, repo_root) if "links" in checks else []

    return missing, extra, link_issues, line_reference_issues, repo_path_issues, inline_reference_issues


def _row(
    issue: LinkIssue | RepoPathIssue | LineNumberReferenceIssue | InlineDocReferenceIssue, root: Path, text: str
) -> str:
    return f"{issue.source.relative_to(root).as_posix()}:{issue.line}: {text}"


def main() -> int:
    args = parse_args()
    doc_root: Path = args.doc_root.resolve()
    readme: Path = args.readme.resolve()
    repo_root = args.repo_root.resolve() if args.repo_root else doc_root.parent
    checks: set[str] = set(args.check or DEFAULT_CHECKS)

    if not doc_root.is_dir():
        print(f"❌ Documentation root not found: {doc_root}", file=sys.stderr)
        return 1
    if not readme.is_file():
        print(f"❌ README file not found: {readme}", file=sys.stderr)
        return 1

    missing, extra, link_issues, line_reference_issues, repo_path_issues, inline_reference_issues = run_check(
        doc_root,
        readme,
        repo_root,
        checks,
    )

    readme_display = readme.relative_to(repo_root).as_posix()
    sections = [
        (f"{readme_display} is missing links for:", missing),
        (f"{readme_display} references files that do not exist:", extra),
        (
            "Local documentation links are broken:",
            [_row(i, repo_root, f"{i.target} ({i.reason})") for i in link_issues],
        ),
        (
            "Documentation must not use line-numbered code references "
            "(use stable symbols, function/class names, or repository-relative file paths):",
            [_row(i, repo_root, i.reference) for i in line_reference_issues],
        ),
        (
            "Docs markdown references must be links like [label](relative/doc.md#anchor), not inline code:",
            [_row(i, repo_root, i.target) for i in inline_reference_issues],
        ),
        (
            "Repository-relative paths in docs do not exist:",
            [_row(i, repo_root, f"{i.target} ({i.reason})") for i in repo_path_issues],
        ),
    ]
    failing = [section for section in sections if section[1]]
    if failing:
        for header, rows in failing:
            print(f"❌ {header}", file=sys.stderr)
            for row in rows:
                print(f"  - {row}", file=sys.stderr)
        return 1

    print(
        f"✅ Documentation checks passed: {readme_display} links match {doc_root.relative_to(repo_root).as_posix()}/ "
        "markdown files, local docs links resolve, and code references omit line numbers."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
