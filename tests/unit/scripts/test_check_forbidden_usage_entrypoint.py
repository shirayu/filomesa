"""Tests for check_forbidden_usage entrypoint module coverage."""

from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


def test_entrypoint_module_imports() -> None:
    script_path = (
        Path(__file__).parent.parent.parent.parent
        / "scripts"
        / "lint"
        / "py"
        / "architecture"
        / "check_forbidden_usage.py"
    )
    spec = spec_from_file_location("check_forbidden_usage_entry", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.__doc__ is not None
