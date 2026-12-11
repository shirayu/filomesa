"""Tests for scripts.generate.workflow_types."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

from scripts.generate.workflow_types.generate_workflow_types import main


class TestMain:
    def test_writes_openapi_json_output(self, tmp_path: Path) -> None:
        output = tmp_path / "workflow_types.json"
        with patch.object(sys, "argv", ["generate_workflow_types.py", "--output", str(output)]):
            result = main()
        assert result == 0
        assert output.exists()
        data = json.loads(output.read_text(encoding="utf-8"))
        assert data.get("openapi") == "3.1.0"
        assert "components" in data

    def test_creates_parent_directories_for_output(self, tmp_path: Path) -> None:
        output = tmp_path / "deep" / "dir" / "schema.json"
        with patch.object(sys, "argv", ["generate_workflow_types.py", "--output", str(output)]):
            result = main()
        assert result == 0
        assert output.exists()

    def test_writes_runtime_output_when_provided(self, tmp_path: Path) -> None:
        output = tmp_path / "schema.json"
        runtime_output = tmp_path / "contracts.ts"
        with patch.object(
            sys,
            "argv",
            ["generate_workflow_types.py", "--output", str(output), "--runtime-output", str(runtime_output)],
        ):
            result = main()
        assert result == 0
        assert runtime_output.exists()
        ts_content = runtime_output.read_text(encoding="utf-8")
        assert "auto-generated" in ts_content

    def test_skips_runtime_output_when_not_provided(self, tmp_path: Path) -> None:
        output = tmp_path / "schema.json"
        runtime_output = tmp_path / "contracts.ts"
        with patch.object(sys, "argv", ["generate_workflow_types.py", "--output", str(output)]):
            result = main()
        assert result == 0
        assert not runtime_output.exists()

    def test_creates_parent_directories_for_runtime_output(self, tmp_path: Path) -> None:
        output = tmp_path / "schema.json"
        runtime_output = tmp_path / "sub" / "contracts.ts"
        with patch.object(
            sys,
            "argv",
            ["generate_workflow_types.py", "--output", str(output), "--runtime-output", str(runtime_output)],
        ):
            result = main()
        assert result == 0
        assert runtime_output.exists()
