"""Independent fixture coverage for Python comment-exemption recognition."""

import json
from pathlib import Path

from scripts.packages.test_quality.exemption import parse_python_exemption


def test_python_comment_exemption_fixture() -> None:
    fixture_path = Path("config/lint/comment-exemption-fixtures.json")
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    for row in fixture["accepted"]:
        if row["language"] != "python":
            continue
        parsed = parse_python_exemption(row["source"])
        assert parsed is not None
        assert parsed.rule == row["rule"]
    for row in fixture["rejected"]:
        if row["language"] == "python":
            assert parse_python_exemption(row["source"]) is None
