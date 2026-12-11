"""Tests for scripts.audit.octocov.octocov_custom_metrics."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.audit.octocov.octocov_custom_metrics import build_metrics, main, read_coverage_percent


def _write_coverage_xml(path: Path, line_rate: float) -> None:
    root = ET.Element("coverage")
    root.set("line-rate", str(line_rate))
    ET.ElementTree(root).write(str(path))


def _write_coverage_xml_lines(path: Path, valid: int, covered: int) -> None:
    root = ET.Element("coverage")
    root.set("lines-valid", str(valid))
    root.set("lines-covered", str(covered))
    ET.ElementTree(root).write(str(path))


class TestReadCoveragePercent:
    def test_reads_line_rate_attribute(self, tmp_path: Path) -> None:
        xml_file = tmp_path / "coverage.xml"
        _write_coverage_xml(xml_file, 0.85)
        result = read_coverage_percent(xml_file)
        assert abs(result - 85.0) < 0.01

    def test_reads_lines_valid_and_covered(self, tmp_path: Path) -> None:
        xml_file = tmp_path / "coverage.xml"
        _write_coverage_xml_lines(xml_file, valid=200, covered=150)
        result = read_coverage_percent(xml_file)
        assert abs(result - 75.0) < 0.01

    def test_returns_zero_when_no_lines_valid(self, tmp_path: Path) -> None:
        xml_file = tmp_path / "coverage.xml"
        _write_coverage_xml_lines(xml_file, valid=0, covered=0)
        result = read_coverage_percent(xml_file)
        assert result == 0.0

    def test_raises_file_not_found_when_missing(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError, match="coverage file not found"):
            read_coverage_percent(tmp_path / "nonexistent.xml")

    def test_raises_value_error_for_unsupported_format(self, tmp_path: Path) -> None:
        xml_file = tmp_path / "bad.xml"
        root = ET.Element("coverage")
        ET.ElementTree(root).write(str(xml_file))
        with pytest.raises(ValueError, match="unsupported coverage format"):
            read_coverage_percent(xml_file)

    def test_full_coverage(self, tmp_path: Path) -> None:
        xml_file = tmp_path / "coverage.xml"
        _write_coverage_xml(xml_file, 1.0)
        result = read_coverage_percent(xml_file)
        assert abs(result - 100.0) < 0.01

    def test_zero_coverage(self, tmp_path: Path) -> None:
        xml_file = tmp_path / "coverage.xml"
        _write_coverage_xml(xml_file, 0.0)
        result = read_coverage_percent(xml_file)
        assert result == 0.0


class TestBuildMetrics:
    def test_returns_correct_structure(self) -> None:
        payload = build_metrics(backend=80.1, frontend=90.2)
        assert payload.key == "coverage_by_area"
        assert payload.name == "Coverage by Area"
        assert len(payload.metrics) == 2

    def test_backend_metric_values(self) -> None:
        payload = build_metrics(backend=75.6789, frontend=50.0)
        backend = next(m for m in payload.metrics if m.key == "backend_coverage")
        assert backend.value == 75.7
        assert backend.unit == "%"

    def test_frontend_metric_values(self) -> None:
        payload = build_metrics(backend=50.0, frontend=66.666)
        frontend = next(m for m in payload.metrics if m.key == "frontend_coverage")
        assert frontend.value == 66.7
        assert frontend.unit == "%"


class TestMain:
    def test_writes_json_output(self, tmp_path: Path) -> None:
        backend_xml = tmp_path / "backend.xml"
        frontend_xml = tmp_path / "frontend.xml"
        output_json = tmp_path / "metrics.json"
        _write_coverage_xml(backend_xml, 0.80)
        _write_coverage_xml(frontend_xml, 0.90)

        with patch.object(
            sys, "argv", ["octocov_custom_metrics.py", str(backend_xml), str(frontend_xml), str(output_json)]
        ):
            result = main()

        assert result == 0
        assert output_json.exists()
        data = json.loads(output_json.read_text(encoding="utf-8"))
        assert data["key"] == "coverage_by_area"
        assert len(data["metrics"]) == 2

    def test_creates_parent_directories(self, tmp_path: Path) -> None:
        backend_xml = tmp_path / "backend.xml"
        frontend_xml = tmp_path / "frontend.xml"
        output_json = tmp_path / "sub" / "metrics.json"
        _write_coverage_xml(backend_xml, 0.70)
        _write_coverage_xml(frontend_xml, 0.95)

        with patch.object(
            sys, "argv", ["octocov_custom_metrics.py", str(backend_xml), str(frontend_xml), str(output_json)]
        ):
            result = main()

        assert result == 0
        assert output_json.exists()

    def test_returns_2_when_wrong_arg_count(self, tmp_path: Path) -> None:
        with patch.object(sys, "argv", ["octocov_custom_metrics.py", "only_one_arg"]):
            result = main()
        assert result == 2
