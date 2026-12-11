"""Utilities for coverage parsing and formatting."""

from __future__ import annotations

import math
import re
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree

from pydantic import BaseModel

# regex: justified - extracts covered/valid branch counts from Cobertura's "(n/m)" condition-coverage text
_CONDITION_COVERAGE_RE = re.compile(r"\((\d+)/(\d+)\)")


class CoverageStats(BaseModel):
    """Coverage statistics parsed from a Cobertura XML report."""

    total_covered: int
    total_statements: int
    total_branches_covered: int
    total_branches_valid: int
    file_stats: dict[Path, tuple[int, int, int, int]]


def parse_coverage_report(path: Path | None, repo_root: Path) -> CoverageStats | None:
    """Parse Cobertura XML coverage report."""
    if path is None or not path.exists():
        return None
    try:
        root = ElementTree.parse(path).getroot()
    except ElementTree.ParseError, OSError:
        return None

    sources = _extract_sources(root)
    total_covered = 0
    total_statements = 0
    total_branches_covered = 0
    total_branches_valid = 0
    file_stats: dict[Path, tuple[int, int, int, int]] = {}

    for file_path, line_cov, line_stmts, br_cov, br_valid in _iter_file_entries(root, sources, repo_root):
        file_stats[file_path] = (line_cov, line_stmts, br_cov, br_valid)
        total_covered += line_cov
        total_statements += line_stmts
        total_branches_covered += br_cov
        total_branches_valid += br_valid

    if not file_stats:
        total_covered, total_statements = _fallback_totals(root)

    if total_branches_valid == 0:
        total_branches_covered, total_branches_valid = _extract_branch_totals(root)

    return CoverageStats(
        total_covered=total_covered,
        total_statements=total_statements,
        total_branches_covered=total_branches_covered,
        total_branches_valid=total_branches_valid,
        file_stats=file_stats,
    )


def coverage_rate(stats: CoverageStats | None) -> tuple[int, int] | None:
    """Return (covered, total) line counts from stats."""
    if stats is None or stats.total_statements == 0:
        return None
    return stats.total_covered, stats.total_statements


def branch_coverage_rate(stats: CoverageStats | None) -> tuple[int, int] | None:
    """Return (covered, total) branch counts from stats."""
    if stats is None or stats.total_branches_valid == 0:
        return None
    return stats.total_branches_covered, stats.total_branches_valid


def coverage_for_directory(stats: CoverageStats | None, target_dir: Path) -> tuple[int, int] | None:
    """Return (covered, total) line counts for files inside a directory."""
    if stats is None:
        return None
    abs_target = target_dir.resolve()
    covered = 0
    statements = 0
    for file_path, (file_covered, file_statements, _br_cov, _br_valid) in stats.file_stats.items():
        if _path_is_relative_to(file_path, abs_target):
            covered += file_covered
            statements += file_statements
    if statements == 0:
        return None
    return covered, statements


def branch_coverage_for_directory(stats: CoverageStats | None, target_dir: Path) -> tuple[int, int] | None:
    """Return (covered, total) branch counts for files inside a directory."""
    if stats is None:
        return None
    abs_target = target_dir.resolve()
    covered = 0
    valid = 0
    for file_path, (_line_cov, _line_stmts, br_cov, br_valid) in stats.file_stats.items():
        if _path_is_relative_to(file_path, abs_target):
            covered += br_cov
            valid += br_valid
    if valid == 0:
        return None
    return covered, valid


def parse_junit_report(path: Path | None) -> int | None:
    """Return total test count from a JUnit XML report."""
    root = _parse_junit_root(path)
    if root is None:
        return None
    try:
        # JUnit XML may have tests count on root (<testsuites>) or first child (<testsuite>)
        raw = root.attrib.get("tests")
        if raw is None:
            testsuite = root.find("testsuite")
            if testsuite is not None:
                raw = testsuite.attrib.get("tests")
        return int(raw) if raw is not None else None
    except ValueError:
        return None


def count_junit_tests_for_prefix(path: Path | None, classname_prefix: str) -> int | None:
    """Count testcase elements whose classname starts with the given prefix."""
    root = _parse_junit_root(path)
    if root is None:
        return None
    count = sum(1 for tc in root.findall(".//testcase") if tc.attrib.get("classname", "").startswith(classname_prefix))
    return count


def _parse_junit_root(path: Path | None) -> ElementTree.Element | None:
    if path is None or not path.exists():
        return None
    try:
        return ElementTree.parse(path).getroot()
    except ElementTree.ParseError, OSError:
        return None


_PERCENT_WIDTH = len("100.00")
_FRACTION_NUMBER_WIDTH = 5


def format_coverage(counts: tuple[int, int] | None) -> str:
    """Format a (covered, total) coverage pair for display, icon/%//-column-aligned."""
    if counts is None:
        return "-"
    covered, total = counts
    rate = (covered / total) * 100
    if rate >= 100:
        icon = "✅"
        display = 100.0
    else:
        # Floor (not round) so e.g. 99.995 shows as 99.99%, never 100.00%.
        display = math.floor(rate * 100) / 100
        if rate >= 90:
            icon = "⚪"
        elif rate >= 70:
            icon = "\U0001f7e1"
        else:
            icon = "\U0001f534"
    percent = f"{display:.2f}".rjust(_PERCENT_WIDTH)
    covered_text = str(covered).rjust(_FRACTION_NUMBER_WIDTH)
    total_text = str(total).rjust(_FRACTION_NUMBER_WIDTH)
    return f"{icon} {percent}% ({covered_text}/{total_text})"


def build_absolute_path(filename: str, sources: list[Path], repo_root: Path) -> Path:
    """Build an absolute path from coverage filename and sources."""
    file_path = Path(filename)
    if file_path.is_absolute():
        return file_path
    for source in sources:
        candidate = (source / file_path).resolve()
        if candidate.exists():
            return candidate
    if sources:
        return (sources[0] / file_path).resolve()
    return (repo_root / file_path).resolve()


def _extract_sources(root: ElementTree.Element) -> list[Path]:
    sources: list[Path] = []
    sources_elem = root.find("sources")
    if sources_elem is None:
        return sources
    for source_elem in sources_elem.findall("source"):
        if source_elem.text:
            source_text = source_elem.text.strip()
            if source_text:
                sources.append(Path(source_text))
    return sources


def _iter_file_entries(
    root: ElementTree.Element,
    sources: list[Path],
    repo_root: Path,
) -> Iterator[tuple[Path, int, int, int, int]]:
    for class_elem in root.findall(".//class"):
        filename = class_elem.attrib.get("filename")
        if not filename:
            continue
        abs_path = build_absolute_path(filename, sources, repo_root)
        lines_elem = class_elem.find("lines")
        if lines_elem is None:
            continue
        line_cov, line_stmts, br_cov, br_valid = _calculate_totals(lines_elem)
        yield abs_path.resolve(), line_cov, line_stmts, br_cov, br_valid


def _calculate_totals(lines_elem: ElementTree.Element) -> tuple[int, int, int, int]:
    line_covered = 0
    line_statements = 0
    br_covered = 0
    br_valid = 0
    for line_elem in lines_elem.findall("line"):
        line_statements += 1
        try:
            hits = int(line_elem.attrib.get("hits", "0"))
        except ValueError:
            hits = 0
        if hits > 0:
            line_covered += 1
        condition = line_elem.attrib.get("condition-coverage")
        if condition:
            m = _CONDITION_COVERAGE_RE.search(condition)
            if m:
                br_covered += int(m.group(1))
                br_valid += int(m.group(2))
    return line_covered, line_statements, br_covered, br_valid


def _fallback_totals(root: ElementTree.Element) -> tuple[int, int]:
    line_rate = root.attrib.get("line-rate")
    lines_valid = root.attrib.get("lines-valid")
    if line_rate and lines_valid:
        try:
            total_statements = int(lines_valid)
            total_covered = int(float(line_rate) * total_statements)
            return total_covered, total_statements
        except ValueError:
            return 0, 0
    return 0, 0


def _extract_branch_totals(root: ElementTree.Element) -> tuple[int, int]:
    try:
        covered = int(root.attrib.get("branches-covered", "0"))
        valid = int(root.attrib.get("branches-valid", "0"))
        return covered, valid
    except ValueError:
        return 0, 0


def _path_is_relative_to(path: Path, other: Path) -> bool:
    try:
        path.relative_to(other)
        return True
    except ValueError:
        return False
