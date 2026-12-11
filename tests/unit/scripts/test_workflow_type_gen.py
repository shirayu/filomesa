"""Tests for scripts.generate.workflow_types.utils, workflow_type_gen_openapi, workflow_type_gen_ts."""

from __future__ import annotations

from typing import cast

from scripts.generate.workflow_types.openapi import build_openapi_schema
from scripts.generate.workflow_types.ts import _render_enum_ts_block, render_runtime_contracts_ts
from scripts.generate.workflow_types.utils import JsonLike, replace_defs_ref


class TestReplaceDefs:
    def test_replaces_defs_ref_in_string(self) -> None:
        result = replace_defs_ref("#/$defs/MyModel")
        assert result == "#/components/schemas/MyModel"

    def test_leaves_other_strings_unchanged(self) -> None:
        result = replace_defs_ref("some_other_string")
        assert result == "some_other_string"

    def test_replaces_in_list(self) -> None:
        result = replace_defs_ref(["#/$defs/A", "#/$defs/B"])
        assert result == ["#/components/schemas/A", "#/components/schemas/B"]

    def test_replaces_in_nested_dict(self) -> None:
        value: dict[str, JsonLike] = {"$ref": "#/$defs/Foo", "nested": {"$ref": "#/$defs/Bar"}}
        result = replace_defs_ref(value)
        assert isinstance(result, dict)
        assert result["$ref"] == "#/components/schemas/Foo"
        assert isinstance(result["nested"], dict)
        assert result["nested"]["$ref"] == "#/components/schemas/Bar"

    def test_passes_through_non_string_primitives(self) -> None:
        assert replace_defs_ref(42) == 42
        assert replace_defs_ref(3.14) == 3.14
        assert replace_defs_ref(True) is True
        assert replace_defs_ref(None) is None

    def test_replaces_multiple_occurrences_in_string(self) -> None:
        result = replace_defs_ref("#/$defs/A and #/$defs/B")
        assert result == "#/components/schemas/A and #/components/schemas/B"


class TestBuildOpenApiSchema:
    def test_returns_dict_with_openapi_field(self) -> None:
        schema = build_openapi_schema()
        assert schema.get("openapi") == "3.1.0"

    def test_has_info_block(self) -> None:
        schema = build_openapi_schema()
        assert "info" in schema
        assert isinstance(schema["info"], dict)

    def test_has_components_schemas(self) -> None:
        schema = build_openapi_schema()
        assert "components" in schema
        components = schema["components"]
        assert isinstance(components, dict)
        assert "schemas" in components

    def test_workflow_definition_in_schemas(self) -> None:
        schema = build_openapi_schema()
        components = cast(dict[str, JsonLike], schema["components"])
        schemas = cast(dict[str, JsonLike], components["schemas"])
        assert "WorkflowDefinition" in schemas

    def test_no_raw_defs_refs_in_output(self) -> None:
        schema = build_openapi_schema()
        schema_str = str(schema)
        assert "#/$defs/" not in schema_str

    def test_has_paths(self) -> None:
        schema = build_openapi_schema()
        assert "paths" in schema
        paths = schema["paths"]
        assert isinstance(paths, dict)
        assert len(paths) > 0


class TestRenderEnumTsBlock:
    def test_renders_const_and_array(self) -> None:
        from enum import Enum

        class Color(Enum):
            RED = "red"
            BLUE = "blue"

        lines: list[str] = []
        _render_enum_ts_block(lines, "COLOR", "COLORS", "Color", Color)
        joined = "\n".join(lines)
        assert "export const COLOR = {" in joined
        assert 'RED: "red",' in joined
        assert 'BLUE: "blue",' in joined
        assert '} as const satisfies Record<string, import("./types.gen").Color>;' in joined
        assert "export type Color = (typeof COLOR)[keyof typeof COLOR];" in joined
        assert "export const COLORS = [" in joined
        assert "COLOR.RED," in joined
        assert "COLOR.BLUE," in joined
        assert "] as const satisfies readonly Color[];" in joined


class TestRenderRuntimeContractsTs:
    def test_contains_auto_generated_comment(self) -> None:
        content = render_runtime_contracts_ts()
        assert "auto-generated" in content

    def test_contains_workflow_trigger_type(self) -> None:
        content = render_runtime_contracts_ts()
        assert "WORKFLOW_TRIGGER_TYPE" in content

    def test_contains_workflow_step_type(self) -> None:
        content = render_runtime_contracts_ts()
        assert "WORKFLOW_STEP_TYPE" in content

    def test_contains_contract_keys(self) -> None:
        content = render_runtime_contracts_ts()
        assert "WORKFLOW_CONTRACT_KEYS" in content

    def test_contains_workflow_defaults(self) -> None:
        content = render_runtime_contracts_ts()
        assert "WORKFLOW_DEFAULTS" in content

    def test_contains_when_validation_limits(self) -> None:
        content = render_runtime_contracts_ts()
        assert "WHEN_VALIDATION_LIMITS" in content

    def test_imports_types_from_types_gen(self) -> None:
        content = render_runtime_contracts_ts()
        assert 'import("./types.gen")' in content
