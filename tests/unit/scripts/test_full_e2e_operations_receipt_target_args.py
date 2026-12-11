"""Regression coverage for target arguments that begin with a dash."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from scripts.packages.test_quality.full_e2e_operations_receipt import main as receipt_main


def _write(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    return path


def test_write_operations_metadata_accepts_target_args_starting_with_dash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collection_output = _write(
        tmp_path / "collection.txt",
        "tests/e2e/chat/test_example.py::test_one[chromium]\n1 test collected\n",
    )
    junit = _write(
        tmp_path / "junit.xml",
        '<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
        '<testcase classname="tests.e2e.chat.test_example" name="test_one" time="0.1" />'
        "</testsuite></testsuites>",
    )
    output = tmp_path / "operations.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "prog",
            "--write-operations-json",
            str(output),
            "--run-id",
            "run-1",
            "--collection-output",
            str(collection_output),
            "--junit-xml",
            str(junit),
            "--target-arg=-k",
            "--target-arg",
            "stop test",
        ],
    )

    assert receipt_main() == 0
    assert json.loads(output.read_text(encoding="utf-8"))["target_args"] == ["-k", "stop test"]
