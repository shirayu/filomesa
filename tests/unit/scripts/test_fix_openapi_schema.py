"""Tests for fix-openapi-schema script."""

import json
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import pytest

from tests.factories import validate_json_array, validate_json_object

# Import the script module
script_path = Path(__file__).parent.parent.parent.parent / "scripts" / "generate" / "openapi" / "fix_openapi_schema.py"
spec = spec_from_file_location("fix_openapi_schema", script_path)
assert spec is not None
assert spec.loader is not None
fix_openapi_schema = module_from_spec(spec)
spec.loader.exec_module(fix_openapi_schema)
main = fix_openapi_schema.main
replace_refs = fix_openapi_schema.replace_refs
_resolve_ref = fix_openapi_schema._resolve_ref


def test_replace_refs_rewrites_defs_and_suffixes() -> None:
    schema: dict[str, Any] = {
        "components": {
            "schemas": {
                "Foo-Input": {"type": "object"},
                "Bar": {"type": "object"},
            }
        },
        "paths": {
            "/foo": {"$ref": "#/$defs/Foo"},
            "/bar": [
                {"$ref": "#/$defs/Bar"},
                {"$ref": "#/components/schemas/Baz"},
            ],
        },
    }

    components = validate_json_object(schema["components"])
    schemas = validate_json_object(components["schemas"])
    available = set(schemas.keys())
    replace_refs(schema, available)

    paths = validate_json_object(schema["paths"])
    foo = validate_json_object(paths["/foo"])
    bar = validate_json_array(paths["/bar"])
    bar_first = validate_json_object(bar[0])
    bar_second = validate_json_object(bar[1])

    assert foo["$ref"] == "#/components/schemas/Foo-Input"
    assert bar_first["$ref"] == "#/components/schemas/Bar"
    assert bar_second["$ref"] == "#/components/schemas/Baz"


def test_resolve_ref_prefers_input_output_suffix() -> None:
    available = {"Alpha-Input", "Beta-Output"}

    assert _resolve_ref("#/$defs/Alpha", available) == "#/components/schemas/Alpha-Input"
    assert _resolve_ref("#/$defs/Beta", available) == "#/components/schemas/Beta-Output"


def test_resolve_ref_leaves_unknown_suffix() -> None:
    available = {"Known"}

    assert _resolve_ref("#/$defs/Unknown", available) == "#/components/schemas/Unknown"


def test_main_writes_fixed_schema(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    schema = {
        "components": {"schemas": {"Item-Output": {"type": "object"}}},
        "paths": {"/items": {"$ref": "#/$defs/Item"}},
    }
    input_file = tmp_path / "openapi.json"
    output_file = tmp_path / "openapi.fixed.json"
    input_file.write_text(json.dumps(schema))

    monkeypatch.setattr(sys, "argv", ["fix-openapi-schema.py", str(input_file), str(output_file)])

    result = main()

    assert result == 0
    fixed = validate_json_object(json.loads(output_file.read_text()))
    fixed_paths = validate_json_object(fixed["paths"])
    fixed_items = validate_json_object(fixed_paths["/items"])
    assert fixed_items["$ref"] == "#/components/schemas/Item-Output"


def test_main_invalid_args(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(sys, "argv", ["fix-openapi-schema.py"])

    result = main()
    captured = capsys.readouterr()

    assert result == 1
    assert "Usage:" in captured.out
