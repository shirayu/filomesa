"""Tests for scripts.generate.schemas.generate_llama_swap_models_schema.

Uses small Go source fixtures rather than depending on an actual llama-swap
checkout, so these tests run without ~/3rd/llama-swap present. Git metadata
is constructed by writing .git files directly (no subprocess git calls),
matching how _git_commit_hash() itself avoids subprocess per repo policy.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.generate.schemas.generate_llama_swap_models_schema import (
    _YAML_TAG_RE,
    build_schema,
    main,
    parse_go_structs,
    parse_renderer_output_contract,
)

_MODEL_RECORD_STRUCT = b"""
package server

type modelRecord struct {
\tID            string         `json:"id"`
\tArchitecture  map[string]any `json:"architecture,omitempty"`
\tContextLength int            `json:"context_length,omitempty"`
\tReasoning     *modelReasoning `json:"reasoning,omitempty"`
\tReasoningOptions []modelReasoningOption `json:"reasoning_options,omitempty"`
}

type modelReasoning struct {
\tMandatory bool `json:"mandatory"`
}

type modelReasoningOption struct {
\tType string `json:"type"`
}
"""

_MODEL_CAP_CONFIG_STRUCT = b"""
package config

type ModelCapConfig struct {
\tIn      []string `yaml:"in"`
\tTools   bool     `yaml:"tools"`
\tContext int      `yaml:"context"`
}
"""

_UNRELATED_STRUCT_WITH_UNSUPPORTED_FIELD = b"""
package config

type ModelCapConfig struct {
\tIn []string `yaml:"in"`
}

type OtherConfig struct {
\tWeird complex128 `yaml:"weird"`
}
"""

_RENDER_CAPABILITIES_FUNC = b"""
package server

func renderCapabilities(
\tcaps config.ModelCapConfig,
) (arch map[string]any, capsMap map[string]any, params []string, ctxLen int) {
\tif caps.Empty() {
\t\treturn
\t}
\tif hasIn {
\t\tarch["input_modalities"] = caps.In
\t}
\tif hasIn && hasOut {
\t\tif contains(caps.In, "audio") {
\t\t\tcapsMap["audio_transcriptions"] = true
\t\t}
\t}
\tif caps.Tools {
\t\tcapsMap["function_calling"] = true
\t}
\treturn
}
"""

_FAKE_COMMIT_HASH = "a" * 40


def _write_loose_ref_repo(repo_dir: Path, commit_hash: str = _FAKE_COMMIT_HASH) -> None:
    git_dir = repo_dir / ".git"
    (git_dir / "refs" / "heads").mkdir(parents=True)
    (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git_dir / "refs" / "heads" / "main").write_text(f"{commit_hash}\n", encoding="utf-8")


class TestParseGoStructsJsonTags:
    def test_extracts_scalar_and_opaque_map_fields(self) -> None:
        structs = parse_go_structs(_MODEL_RECORD_STRUCT)

        assert structs["modelRecord"]["properties"]["id"] == {"type": "string"}
        assert structs["modelRecord"]["properties"]["architecture"] == {"type": "object"}
        assert structs["modelRecord"]["properties"]["context_length"] == {"type": "integer"}
        assert structs["modelRecord"]["required"] == [
            "id",
            "architecture",
            "context_length",
            "reasoning",
            "reasoning_options",
        ]

    def test_extracts_pointer_struct_references(self) -> None:
        source = b"""
package server

type modelRecord struct {
\tReasoning *modelReasoning `json:\"reasoning,omitempty\"`
}

type modelReasoning struct {
\tMandatory bool `json:\"mandatory\"`
}
"""

        structs = parse_go_structs(source, struct_names=frozenset({"modelRecord", "modelReasoning"}))

        assert structs["modelRecord"]["properties"]["reasoning"] == {"$ref": "#/$defs/modelReasoning"}


class TestParseGoStructsYamlTags:
    def test_extracts_yaml_tagged_fields_not_json_tags(self) -> None:
        structs = parse_go_structs(_MODEL_CAP_CONFIG_STRUCT, _YAML_TAG_RE)

        assert structs["ModelCapConfig"]["properties"]["in"] == {"type": "array", "items": {"type": "string"}}
        assert structs["ModelCapConfig"]["properties"]["tools"] == {"type": "boolean"}
        assert structs["ModelCapConfig"]["properties"]["context"] == {"type": "integer"}

    def test_struct_names_filter_skips_unrelated_unsupported_fields(self) -> None:
        # Without the filter this would raise on OtherConfig.Weird (complex128).
        structs = parse_go_structs(
            _UNRELATED_STRUCT_WITH_UNSUPPORTED_FIELD, _YAML_TAG_RE, frozenset({"ModelCapConfig"})
        )

        assert set(structs) == {"ModelCapConfig"}
        assert structs["ModelCapConfig"]["properties"]["in"] == {"type": "array", "items": {"type": "string"}}

    def test_missing_struct_name_filter_raises_on_unrelated_unsupported_field(self) -> None:
        with pytest.raises(ValueError, match="Unknown Go type"):
            parse_go_structs(_UNRELATED_STRUCT_WITH_UNSUPPORTED_FIELD, _YAML_TAG_RE)


class TestParseRendererOutputContract:
    def test_extracts_keys_with_accumulated_conditions(self) -> None:
        output = parse_renderer_output_contract(_RENDER_CAPABILITIES_FUNC, "renderCapabilities", ("arch", "capsMap"))

        assert output["arch"] == [{"key": "input_modalities", "condition": "hasIn"}]
        assert output["capsMap"] == [
            {"key": "audio_transcriptions", "condition": 'hasIn && hasOut && contains(caps.In, "audio")'},
            {"key": "function_calling", "condition": "caps.Tools"},
        ]

    def test_renamed_key_changes_extracted_output(self) -> None:
        """Mutation check: renaming the Go-source key must change what this parses.

        This is the drift-detection guarantee itself: if this test still
        passed after a rename, the parser would be blind to upstream renames.
        """
        mutated = _RENDER_CAPABILITIES_FUNC.replace(b'"input_modalities"', b'"modalities_in"')

        output = parse_renderer_output_contract(mutated, "renderCapabilities", ("arch", "capsMap"))

        assert output["arch"] == [{"key": "modalities_in", "condition": "hasIn"}]

    def test_missing_function_raises(self) -> None:
        with pytest.raises(ValueError, match="not found"):
            parse_renderer_output_contract(_RENDER_CAPABILITIES_FUNC, "doesNotExist", ("arch", "capsMap"))


class TestBuildSchema:
    def test_records_source_commit_and_all_three_contracts(self, tmp_path: Path) -> None:
        (tmp_path / "internal" / "server").mkdir(parents=True)
        (tmp_path / "internal" / "config").mkdir(parents=True)
        api_go = _MODEL_RECORD_STRUCT + b"\n" + _RENDER_CAPABILITIES_FUNC
        (tmp_path / "internal" / "server" / "api.go").write_bytes(api_go)
        (tmp_path / "internal" / "config" / "model_config.go").write_bytes(_MODEL_CAP_CONFIG_STRUCT)
        _write_loose_ref_repo(tmp_path)

        schema = build_schema(tmp_path, "internal/server/api.go", "internal/config/model_config.go")

        assert schema["_meta"]["source_repo_commit"] == _FAKE_COMMIT_HASH
        assert schema["_meta"]["source_files"]["response"] == "internal/server/api.go"
        assert schema["_meta"]["source_files"]["config_input"] == "internal/config/model_config.go"
        assert "modelRecord" in schema["$defs"]
        assert "modelReasoning" in schema["$defs"]
        assert "modelReasoningOption" in schema["$defs"]
        assert "ModelCapConfig" in schema["$defs"]
        assert schema["rendererOutput"]["function"] == "renderCapabilities"
        assert schema["rendererOutput"]["architecture"] == [{"key": "input_modalities", "condition": "hasIn"}]


class TestMain:
    def test_writes_output_file(self, tmp_path: Path) -> None:
        source_dir = tmp_path / "llama-swap"
        (source_dir / "internal" / "server").mkdir(parents=True)
        (source_dir / "internal" / "config").mkdir(parents=True)
        api_go = _MODEL_RECORD_STRUCT + b"\n" + _RENDER_CAPABILITIES_FUNC
        (source_dir / "internal" / "server" / "api.go").write_bytes(api_go)
        (source_dir / "internal" / "config" / "model_config.go").write_bytes(_MODEL_CAP_CONFIG_STRUCT)
        _write_loose_ref_repo(source_dir)

        output = tmp_path / "out" / "schema.gen.json"
        argv = [
            "generate_llama_swap_models_schema.py",
            "--source",
            str(source_dir),
            "--output",
            str(output),
        ]
        with patch("sys.argv", argv):
            result = main()

        assert result == 0
        assert output.exists()
        assert output.read_text(encoding="utf-8").endswith("\n")
