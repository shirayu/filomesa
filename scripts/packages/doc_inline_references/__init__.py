"""Detect docs inline-code references to docs markdown files that must be markdown links."""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel

# regex: justified - matches single-backtick inline code spans in prose lines
INLINE_CODE_PATTERN = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
NON_LITERAL_PATH_CHARACTERS = " *?[]{}<>$"


class InlineDocReferenceIssue(BaseModel, frozen=True):
    """Inline-code reference to a docs markdown file that should be a markdown link."""

    source: Path
    line: int
    target: str


def iter_inline_code_spans_outside_fences(path: Path) -> Iterable[tuple[int, str]]:
    """Yield inline code spans from prose lines, skipping fenced blocks and code-formatted link labels."""
    fence: tuple[str, int] | None = None
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if fence is not None:
            marker = _fence_marker(line)
            if marker is not None and marker[0] == fence[0] and marker[1] >= fence[1] and not marker[2].strip():
                fence = None
            continue
        marker = _fence_marker(line)
        if marker is not None and (marker[0] == "~" or "`" not in marker[2]):
            fence = (marker[0], marker[1])
            continue
        for match in INLINE_CODE_PATTERN.finditer(line):
            if line[: match.start()].endswith("[") and line[match.end() :].startswith("]("):
                continue
            yield line_number, match.group(1)


def _fence_marker(line: str) -> tuple[str, int, str] | None:
    """Return a Markdown fence marker's character, run length, and trailing text."""
    indentation = len(line) - len(line.lstrip(" "))
    if indentation > 3 or indentation == len(line):
        return None
    content = line[indentation:]
    character = content[0]
    if character not in ("`", "~"):
        return None
    marker_length = len(content) - len(content.lstrip(character))
    if marker_length < 3:
        return None
    return character, marker_length, content[marker_length:]


def resolves_to_doc_file(source: Path, target: str, doc_root: Path, repo_root: Path) -> bool:
    """Return whether a code span names an existing markdown file under the docs root."""
    path_part = target.partition("#")[0]
    if not path_part.endswith(".md") or any(character in path_part for character in NON_LITERAL_PATH_CHARACTERS):
        return False
    resolved_root = doc_root.resolve()
    for base in (repo_root, source.parent):
        candidate = (base / path_part).resolve()
        if candidate.is_file() and candidate.is_relative_to(resolved_root):
            return True
    return False


def collect_inline_doc_reference_issues(doc_root: Path, repo_root: Path) -> list[InlineDocReferenceIssue]:
    """Return inline-code references to docs markdown files; they must be markdown links."""
    return [
        InlineDocReferenceIssue(source=source, line=line_number, target=code_span)
        for source in sorted(doc_root.rglob("*.md"))
        for line_number, code_span in iter_inline_code_spans_outside_fences(source)
        if resolves_to_doc_file(source, code_span, doc_root, repo_root)
    ]
