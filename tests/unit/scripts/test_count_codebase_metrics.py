"""Tests for scripts.audit.codebase.metrics."""

from __future__ import annotations

import textwrap
from pathlib import Path

from scripts.audit.codebase.metrics import (
    _FRACTION_NUMBER_WIDTH,
    _PERCENT_WIDTH,
    CoverageStats,
    branch_coverage_for_directory,
    branch_coverage_rate,
    build_absolute_path,
    count_junit_tests_for_prefix,
    coverage_for_directory,
    coverage_rate,
    format_coverage,
    parse_coverage_report,
    parse_junit_report,
)


def _write_xml(path: Path, content: str) -> None:
    path.write_text(textwrap.dedent(content).strip() + "\n", encoding="utf-8")


def test_parse_coverage_report_missing_path(tmp_path: Path) -> None:
    missing = tmp_path / "missing.xml"
    assert parse_coverage_report(missing, tmp_path) is None


def test_parse_coverage_report_invalid_xml(tmp_path: Path) -> None:
    xml_path = tmp_path / "bad.xml"
    xml_path.write_text("<xml><broken>", encoding="utf-8")
    assert parse_coverage_report(xml_path, tmp_path) is None


def test_parse_coverage_report_collects_file_stats(tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    file_path = src_dir / "module.py"
    file_path.write_text("line1\nline2\n", encoding="utf-8")

    xml_path = tmp_path / "coverage.xml"
    _write_xml(
        xml_path,
        f"""
        <coverage line-rate="0.5" lines-valid="2">
          <sources>
            <source>{src_dir}</source>
          </sources>
          <packages>
            <package name="." line-rate="0.5">
              <classes>
                <class name="module" filename="module.py">
                  <lines>
                    <line number="1" hits="1"/>
                    <line number="2" hits="0"/>
                  </lines>
                </class>
              </classes>
            </package>
          </packages>
        </coverage>
        """,
    )

    stats = parse_coverage_report(xml_path, tmp_path)
    assert stats is not None
    assert stats.total_covered == 1
    assert stats.total_statements == 2
    assert file_path.resolve() in stats.file_stats


def test_parse_coverage_report_fallback_totals(tmp_path: Path) -> None:
    xml_path = tmp_path / "coverage.xml"
    _write_xml(
        xml_path,
        """
        <coverage line-rate="0.25" lines-valid="4">
          <packages />
        </coverage>
        """,
    )

    stats = parse_coverage_report(xml_path, tmp_path)
    assert stats is not None
    assert stats.total_covered == 1
    assert stats.total_statements == 4


def test_parse_coverage_report_handles_invalid_hits(tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "module.py").write_text("line1\n", encoding="utf-8")

    xml_path = tmp_path / "coverage.xml"
    _write_xml(
        xml_path,
        f"""
        <coverage line-rate="0.0" lines-valid="1">
          <sources>
            <source>{src_dir}</source>
          </sources>
          <packages>
            <package name="." line-rate="0.0">
              <classes>
                <class name="module" filename="module.py">
                  <lines>
                    <line number="1" hits="nope"/>
                  </lines>
                </class>
              </classes>
            </package>
          </packages>
        </coverage>
        """,
    )

    stats = parse_coverage_report(xml_path, tmp_path)
    assert stats is not None
    assert stats.total_covered == 0
    assert stats.total_statements == 1


def test_coverage_rate_and_format() -> None:
    stats = CoverageStats(
        total_covered=3, total_statements=4, total_branches_covered=0, total_branches_valid=0, file_stats={}
    )
    assert coverage_rate(stats) == (3, 4)
    assert format_coverage(None) == "-"

    def _expect(icon: str, percent: str, covered: int, total: int) -> str:
        p = percent.rjust(_PERCENT_WIDTH)
        c = str(covered).rjust(_FRACTION_NUMBER_WIDTH)
        t = str(total).rjust(_FRACTION_NUMBER_WIDTH)
        return f"{icon} {p}% ({c}/{t})"

    # Icon, "%", and "/" all line up across rows via fixed-width padding.
    assert format_coverage((3, 4)) == _expect("\U0001f7e1", "75.00", 3, 4)
    assert format_coverage((4, 4)) == _expect("✅", "100.00", 4, 4)
    assert format_coverage((19999, 20000)) == _expect("⚪", "99.99", 19999, 20000)
    assert format_coverage((19, 20)) == _expect("⚪", "95.00", 19, 20)
    assert format_coverage((1, 2)) == _expect("\U0001f534", "50.00", 1, 2)


def test_branch_coverage_rate() -> None:
    stats = CoverageStats(
        total_covered=0, total_statements=0, total_branches_covered=3, total_branches_valid=4, file_stats={}
    )
    assert branch_coverage_rate(stats) == (3, 4)
    assert branch_coverage_rate(None) is None
    zero = CoverageStats(
        total_covered=0, total_statements=0, total_branches_covered=0, total_branches_valid=0, file_stats={}
    )
    assert branch_coverage_rate(zero) is None


def test_coverage_for_directory() -> None:
    root = Path("/nonexistent/root")
    stats = CoverageStats(
        total_covered=3,
        total_statements=4,
        total_branches_covered=0,
        total_branches_valid=0,
        file_stats={
            root / "a.py": (1, 2, 1, 4),
            root / "sub" / "b.py": (2, 2, 2, 4),
        },
    )
    assert coverage_for_directory(stats, root) == (3, 4)
    assert coverage_for_directory(stats, root / "missing") is None


def test_branch_coverage_for_directory() -> None:
    root = Path("/nonexistent/root")
    stats = CoverageStats(
        total_covered=0,
        total_statements=0,
        total_branches_covered=3,
        total_branches_valid=8,
        file_stats={
            root / "a.py": (1, 2, 1, 4),
            root / "sub" / "b.py": (2, 2, 2, 4),
        },
    )
    assert branch_coverage_for_directory(stats, root) == (3, 8)
    assert branch_coverage_for_directory(stats, root / "sub") == (2, 4)
    assert branch_coverage_for_directory(stats, root / "missing") is None
    assert branch_coverage_for_directory(None, root) is None


def test_build_absolute_path_prefers_source(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    target = src / "file.py"
    target.write_text("line\n", encoding="utf-8")

    result = build_absolute_path("file.py", [src], tmp_path)
    assert result == target.resolve()


def test_build_absolute_path_absolute_input(tmp_path: Path) -> None:
    target = tmp_path / "abs.py"
    target.write_text("line\n", encoding="utf-8")
    result = build_absolute_path(str(target), [], tmp_path)
    assert result == target


def test_build_absolute_path_uses_first_source_when_missing(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    result = build_absolute_path("missing.py", [source], tmp_path)
    assert result == (source / "missing.py").resolve()


def test_build_absolute_path_fallback_to_repo_root(tmp_path: Path) -> None:
    result = build_absolute_path("missing.py", [], tmp_path)
    assert result == (tmp_path / "missing.py").resolve()


def test_parse_coverage_report_skips_entries_without_lines(tmp_path: Path) -> None:
    xml_path = tmp_path / "coverage.xml"
    _write_xml(
        xml_path,
        """
        <coverage line-rate="0.0" lines-valid="0">
          <packages>
            <package name=".">
              <classes>
                <class name="module" filename="module.py" />
              </classes>
            </package>
          </packages>
        </coverage>
        """,
    )

    stats = parse_coverage_report(xml_path, tmp_path)
    assert stats is not None
    assert stats.file_stats == {}


def test_parse_coverage_report_skips_entries_without_filename(tmp_path: Path) -> None:
    xml_path = tmp_path / "coverage.xml"
    _write_xml(
        xml_path,
        """
        <coverage line-rate="0.0" lines-valid="0">
          <packages>
            <package name=".">
              <classes>
                <class name="module">
                  <lines>
                    <line number="1" hits="1" />
                  </lines>
                </class>
              </classes>
            </package>
          </packages>
        </coverage>
        """,
    )

    stats = parse_coverage_report(xml_path, tmp_path)
    assert stats is not None
    assert stats.file_stats == {}


def test_fallback_totals_invalid_values(tmp_path: Path) -> None:
    xml_path = tmp_path / "coverage.xml"
    _write_xml(
        xml_path,
        """
        <coverage line-rate="oops" lines-valid="nope">
          <packages />
        </coverage>
        """,
    )

    stats = parse_coverage_report(xml_path, tmp_path)
    assert stats is not None
    assert stats.total_covered == 0
    assert stats.total_statements == 0


def test_fallback_totals_missing_values(tmp_path: Path) -> None:
    xml_path = tmp_path / "coverage.xml"
    _write_xml(
        xml_path,
        """
        <coverage>
          <packages />
        </coverage>
        """,
    )

    stats = parse_coverage_report(xml_path, tmp_path)
    assert stats is not None
    assert stats.total_covered == 0
    assert stats.total_statements == 0


def test_parse_junit_report(tmp_path: Path) -> None:
    # pytest-style: <testsuites><testsuite tests="3">
    xml_path = tmp_path / "junit_pytest.xml"
    _write_xml(
        xml_path,
        """
        <testsuites name="pytest tests">
          <testsuite name="pytest" tests="3">
            <testcase classname="tests.unit.domain.test_foo" name="test_a"/>
            <testcase classname="tests.unit.domain.test_foo" name="test_b"/>
            <testcase classname="tests.unit.infra.test_bar" name="test_c"/>
          </testsuite>
        </testsuites>
        """,
    )
    assert parse_junit_report(xml_path) == 3
    assert parse_junit_report(None) is None
    assert parse_junit_report(tmp_path / "missing.xml") is None


def test_parse_junit_report_vitest_style(tmp_path: Path) -> None:
    # vitest-style: <testsuites tests="2">
    xml_path = tmp_path / "junit_vitest.xml"
    _write_xml(
        xml_path,
        """
        <testsuites name="vitest tests" tests="2">
          <testsuite name="foo.test.ts" tests="2">
            <testcase classname="foo.test.ts" name="test_a"/>
            <testcase classname="foo.test.ts" name="test_b"/>
          </testsuite>
        </testsuites>
        """,
    )
    assert parse_junit_report(xml_path) == 2


def test_count_junit_tests_for_prefix(tmp_path: Path) -> None:
    xml_path = tmp_path / "junit.xml"
    _write_xml(
        xml_path,
        """
        <testsuites>
          <testsuite>
            <testcase classname="tests.unit.domain.test_foo" name="test_a"/>
            <testcase classname="tests.unit.domain.test_foo" name="test_b"/>
            <testcase classname="tests.unit.infra.test_bar" name="test_c"/>
          </testsuite>
        </testsuites>
        """,
    )
    assert count_junit_tests_for_prefix(xml_path, "tests.unit.domain.") == 2
    assert count_junit_tests_for_prefix(xml_path, "tests.unit.infra.") == 1
    assert count_junit_tests_for_prefix(xml_path, "tests.unit.missing.") == 0
    assert count_junit_tests_for_prefix(None, "tests.unit.domain.") is None
