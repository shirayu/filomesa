"""Tests for scripts.generate.schemas.generate_litellm_catalog_schema.

Uses a small fixed upstream-schema fixture rather than depending on an actual
LiteLLM checkout, so these tests run without ~/3rd/litellm present. Git
metadata is constructed by writing .git files directly (no subprocess git
calls), matching how _git_commit_hash() itself avoids subprocess per repo
policy.

The literal expected field/type table below is owned by this test file, not
derived from the generator. The same table is applied both to the generator
output for the fixed sample input and to the checked-in snapshot
(config/schema/litellm-model-prices.gen.json), so the snapshot is verified
against an independent expectation instead of only against the generator
that produced it. The table covers the capability-related fields the follow-up
wiring task (litellm_capability_coverage 01-02) will select from.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from scripts.generate.schemas.generate_litellm_catalog_schema import (
    build_schema,
    main,
)

_SCHEMA_FILE_NAME = "model_prices_and_context_window.schema.json"

_FAKE_COMMIT_HASH = "a" * 40

# Independently owned expectation: field name -> exact JSON Schema definition,
# transcribed from LiteLLM's official modelEntry definition. Capability flags
# are boolean and optional; the follow-up wiring task relies on these names
# and types staying stable.
_EXPECTED_MODEL_ENTRY_FIELDS: dict[str, dict[str, Any]] = {
    "supports_vision": {"type": "boolean"},
    "supports_audio_input": {"type": "boolean"},
    "supports_audio_output": {"type": "boolean"},
    "supports_image_input": {"type": "boolean"},
    "supported_modalities": {
        "type": "array",
        "description": "Input modalities the model accepts.",
        "items": {"type": "string", "enum": ["text", "image", "audio", "video"]},
    },
    "supported_output_modalities": {
        "type": "array",
        "description": "Output modalities the model can produce.",
        "items": {"type": "string", "enum": ["text", "image", "audio", "video", "code"]},
    },
    "max_input_tokens": {
        "type": "integer",
        "minimum": 0,
        "description": "Maximum prompt/context tokens the model accepts.",
    },
    "mode": {
        "type": "string",
        "description": "Primary API surface / task type of the model.",
        "enum": [
            "audio_speech",
            "audio_transcription",
            "chat",
            "completion",
            "embedding",
            "image_edit",
            "image_generation",
            "moderation",
            "ocr",
            "realtime",
            "rerank",
            "responses",
            "search",
            "vector_store",
            "video_generation",
        ],
    },
}

_EXPECTED_REQUIRED_FIELDS = ["litellm_provider"]

# Fixed sample input: a reduced modelEntry that carries every expected field
# plus fields outside the expectation table (litellm_provider, a pricing
# field), so verbatim copying is distinguishable from table-driven filtering.
_SAMPLE_MODEL_ENTRY: dict[str, Any] = {
    "type": "object",
    "description": "Pricing, limits, and capability flags for one model.",
    "required": list(_EXPECTED_REQUIRED_FIELDS),
    "properties": {
        "litellm_provider": {"type": "string"},
        "input_cost_per_token": {"type": "number", "minimum": 0},
        **copy.deepcopy(_EXPECTED_MODEL_ENTRY_FIELDS),
    },
    "additionalProperties": True,
}

_SAMPLE_UPSTREAM_SCHEMA: dict[str, Any] = {
    "title": "model_prices_and_context_window",
    "type": "object",
    "properties": {"sample_spec": {"$ref": "#/$defs/modelEntry"}},
    "additionalProperties": {"$ref": "#/$defs/modelEntry"},
    "$defs": {"modelEntry": copy.deepcopy(_SAMPLE_MODEL_ENTRY)},
}

_SNAPSHOT_PATH = Path("config/schema/litellm-model-prices.gen.json")


def _write_loose_ref_repo(repo_dir: Path, commit_hash: str = _FAKE_COMMIT_HASH) -> None:
    git_dir = repo_dir / ".git"
    (git_dir / "refs" / "heads").mkdir(parents=True)
    (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git_dir / "refs" / "heads" / "main").write_text(f"{commit_hash}\n", encoding="utf-8")


def _write_upstream_schema(repo_dir: Path, schema: dict[str, Any]) -> None:
    (repo_dir / _SCHEMA_FILE_NAME).write_text(json.dumps(schema), encoding="utf-8")


def _assert_model_entry_contract(model_entry: dict[str, Any]) -> None:
    """Apply the independent literal expectation to a modelEntry definition.

    Every expected field must be present with its exact schema and stay
    optional (absent from required), and litellm_provider must remain the
    only required field.
    """
    assert model_entry["type"] == "object"
    assert model_entry["required"] == _EXPECTED_REQUIRED_FIELDS
    for field_name, expected_schema in _EXPECTED_MODEL_ENTRY_FIELDS.items():
        assert model_entry["properties"][field_name] == expected_schema
        assert field_name not in model_entry["required"]


class TestBuildSchema:
    def test_copies_model_entry_verbatim_and_records_meta(self, tmp_path: Path) -> None:
        _write_loose_ref_repo(tmp_path)
        _write_upstream_schema(tmp_path, _SAMPLE_UPSTREAM_SCHEMA)

        schema = build_schema(tmp_path, _SCHEMA_FILE_NAME)

        assert schema["_meta"]["source_repo_commit"] == _FAKE_COMMIT_HASH
        assert schema["_meta"]["source_files"]["schema"] == _SCHEMA_FILE_NAME
        assert "$defs.modelEntry" in schema["_meta"]["description"]
        assert "generate_litellm_catalog_schema.py" in schema["_meta"]["description"]
        assert schema["$defs"]["modelEntry"] == _SAMPLE_MODEL_ENTRY

    def test_output_satisfies_independent_field_table(self, tmp_path: Path) -> None:
        _write_loose_ref_repo(tmp_path)
        _write_upstream_schema(tmp_path, _SAMPLE_UPSTREAM_SCHEMA)

        schema = build_schema(tmp_path, _SCHEMA_FILE_NAME)

        _assert_model_entry_contract(schema["$defs"]["modelEntry"])

    def test_renamed_capability_field_changes_extracted_output(self, tmp_path: Path) -> None:
        """Mutation check: renaming an upstream field must change the snapshot.

        This is the drift-detection guarantee itself: if this test still
        passed after a rename, the snapshot would be blind to upstream
        renames of the capability fields.
        """
        mutated = copy.deepcopy(_SAMPLE_UPSTREAM_SCHEMA)
        properties = mutated["$defs"]["modelEntry"]["properties"]
        properties["supports_visual"] = properties.pop("supports_vision")
        _write_loose_ref_repo(tmp_path)
        _write_upstream_schema(tmp_path, mutated)

        schema = build_schema(tmp_path, _SCHEMA_FILE_NAME)

        extracted = schema["$defs"]["modelEntry"]["properties"]
        assert "supports_visual" in extracted
        assert "supports_vision" not in extracted

    def test_missing_model_entry_def_raises(self, tmp_path: Path) -> None:
        upstream = copy.deepcopy(_SAMPLE_UPSTREAM_SCHEMA)
        del upstream["$defs"]["modelEntry"]
        _write_loose_ref_repo(tmp_path)
        _write_upstream_schema(tmp_path, upstream)

        with pytest.raises(ValueError, match="modelEntry"):
            build_schema(tmp_path, _SCHEMA_FILE_NAME)

    def test_model_entry_ref_to_other_def_raises(self, tmp_path: Path) -> None:
        mutated = copy.deepcopy(_SAMPLE_UPSTREAM_SCHEMA)
        mutated["$defs"]["tierLimits"] = {"type": "object"}
        mutated["$defs"]["modelEntry"]["properties"]["tier"] = {"$ref": "#/$defs/tierLimits"}
        _write_loose_ref_repo(tmp_path)
        _write_upstream_schema(tmp_path, mutated)

        with pytest.raises(ValueError, match="\\$ref"):
            build_schema(tmp_path, _SCHEMA_FILE_NAME)


class TestCheckedInSnapshot:
    """The committed snapshot must satisfy the same independent expectation.

    Without this, the generator tests would only re-verify the generator's
    own output and could not catch a stale or hand-edited snapshot.
    """

    def _load_snapshot(self) -> dict[str, Any]:
        return json.loads(_SNAPSHOT_PATH.read_text(encoding="utf-8"))

    def test_snapshot_records_source_commit_metadata(self) -> None:
        meta = self._load_snapshot()["_meta"]

        assert isinstance(meta["source_repo_commit"], str)
        assert len(meta["source_repo_commit"]) == 40
        assert meta["source_files"]["schema"] == _SCHEMA_FILE_NAME

    def test_snapshot_model_entry_matches_expected_table(self) -> None:
        _assert_model_entry_contract(self._load_snapshot()["$defs"]["modelEntry"])


class TestMain:
    def test_writes_output_file(self, tmp_path: Path) -> None:
        source_dir = tmp_path / "litellm"
        source_dir.mkdir()
        _write_loose_ref_repo(source_dir)
        _write_upstream_schema(source_dir, _SAMPLE_UPSTREAM_SCHEMA)

        output = tmp_path / "out" / "schema.gen.json"
        argv = [
            "generate_litellm_catalog_schema.py",
            "--source",
            str(source_dir),
            "--output",
            str(output),
        ]
        with patch("sys.argv", argv):
            result = main()

        assert result == 0
        assert output.exists()
        assert json.loads(output.read_text(encoding="utf-8"))["$defs"]["modelEntry"] == _SAMPLE_MODEL_ENTRY
        assert output.read_text(encoding="utf-8").endswith("\n")
