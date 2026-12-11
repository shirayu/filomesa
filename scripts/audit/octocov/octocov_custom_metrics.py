#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from pydantic import BaseModel


class MetricItem(BaseModel):
    key: str
    name: str
    value: float
    unit: str


class MetricsPayload(BaseModel):
    key: str
    name: str
    metrics: list[MetricItem]


def read_coverage_percent(path: Path) -> float:
    if not path.exists():
        raise FileNotFoundError(f"coverage file not found: {path}")

    root = ET.parse(path).getroot()

    line_rate = root.attrib.get("line-rate")
    if line_rate is not None:
        return float(line_rate) * 100.0

    lines_valid = root.attrib.get("lines-valid")
    lines_covered = root.attrib.get("lines-covered")
    if lines_valid is not None and lines_covered is not None:
        valid = float(lines_valid)
        covered = float(lines_covered)
        return 0.0 if valid == 0 else (covered / valid) * 100.0

    raise ValueError(f"unsupported coverage format: {path}")


def build_metrics(backend: float, frontend: float) -> MetricsPayload:
    return MetricsPayload(
        key="coverage_by_area",
        name="Coverage by Area",
        metrics=[
            MetricItem(
                key="backend_coverage",
                name="Backend Coverage",
                value=round(backend, 1),
                unit="%",
            ),
            MetricItem(
                key="frontend_coverage",
                name="Frontend Coverage",
                value=round(frontend, 1),
                unit="%",
            ),
        ],
    )


def main() -> int:
    if len(sys.argv) != 4:
        print("usage: octocov_custom_metrics.py BACKEND_XML FRONTEND_XML OUTPUT_JSON")
        return 2

    backend_xml = Path(sys.argv[1])
    frontend_xml = Path(sys.argv[2])
    output_json = Path(sys.argv[3])

    backend = read_coverage_percent(backend_xml)
    frontend = read_coverage_percent(frontend_xml)

    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(
        json.dumps(build_metrics(backend, frontend).model_dump()),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
