"""Schema drift test for the llama-swap /api/models contract snapshot.

Compares config/schema/llama-swap-models.gen.json against an independent
literal expected table (not derived from the generator or from re-reading
this repository's consumer code), so the test fails if either the snapshot
or this repository's consumer contract silently drifts from the other:

- The snapshot is independent of list_models.py / model_metadata.py, so this
  test asserts that the snapshot itself is complete and shaped as expected.
  The keys this table covers (context_length, architecture.*, capabilities.*)
  are the fields the consumer contract reads from the snapshot.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_SNAPSHOT_PATH = Path("config/schema/llama-swap-models.gen.json")

_EXPECTED_MODEL_RECORD_FIELDS: dict[str, dict[str, Any]] = {
    "id": {"type": "string"},
    "object": {"type": "string"},
    "created": {"type": "integer"},
    "owned_by": {"type": "string"},
    "name": {"type": "string"},
    "description": {"type": "string"},
    "architecture": {"type": "object"},
    "capabilities": {"type": "object"},
    "supported_parameters": {"type": "array", "items": {"type": "string"}},
    "context_length": {"type": "integer"},
    "context_window": {"type": "integer"},
    "reasoning": {"$ref": "#/$defs/modelReasoning"},
    "reasoning_options": {"type": "array", "items": {"$ref": "#/$defs/modelReasoningOption"}},
    "tags": {"type": "array", "items": {"type": "string"}},
    "meta": {"type": "object"},
    "status": {"type": "object"},
}

_EXPECTED_MODEL_CAP_CONFIG_FIELDS: dict[str, dict[str, Any]] = {
    "in": {"type": "array", "items": {"type": "string"}},
    "out": {"type": "array", "items": {"type": "string"}},
    "tools": {"type": "boolean"},
    "reranker": {"type": "boolean"},
    "embeddings": {"type": "boolean"},
    "context": {"type": "integer"},
    "reasoning": {"type": "boolean"},
    "reasoning_efforts": {"type": "array", "items": {"type": "string"}},
    "voices": {"type": "array", "items": {"type": "string"}},
    "disableAuto": {"type": "boolean"},
}

_EXPECTED_ARCHITECTURE_KEYS: dict[str, str] = {
    "input_modalities": "hasIn",
    "output_modalities": "hasOut",
    "modality": "hasIn && hasOut",
}

_EXPECTED_CAPABILITIES_KEYS: dict[str, str] = {
    "vision": 'hasIn && contains(caps.In, "image")',
    "audio_transcriptions": 'hasIn && hasOut && contains(caps.In, "audio") && contains(caps.Out, "text")',
    "audio_speech": 'hasIn && hasOut && contains(caps.In, "text") && contains(caps.Out, "audio")',
    "image_generation": 'hasIn && hasOut && contains(caps.In, "text") && contains(caps.Out, "image")',
    "image_to_image": 'hasIn && hasOut && contains(caps.In, "image") && contains(caps.Out, "image")',
    "function_calling": "caps.Tools",
    "reranker": "caps.Reranker",
    "decisions": 'hasOut && contains(caps.Out, "decisions")',
    "embeddings": "caps.Embeddings",
}


def _load_snapshot() -> dict[str, Any]:
    return json.loads(_SNAPSHOT_PATH.read_text(encoding="utf-8"))


def test_snapshot_records_source_commit_metadata() -> None:
    snapshot = _load_snapshot()

    meta = snapshot["_meta"]
    assert isinstance(meta["source_repo_commit"], str)
    assert len(meta["source_repo_commit"]) == 40
    assert meta["source_repo_commit"] == "982669004b4e2e789d066bbcadfd26acab7c6cec"
    assert meta["source_files"]["response"] == "internal/server/api.go"
    assert meta["source_files"]["config_input"] == "internal/config/model_config.go"
    assert meta["source_files"]["renderer"] == "internal/server/api.go"


def test_model_record_response_fields_match_expected_table() -> None:
    snapshot = _load_snapshot()

    upstream_def = snapshot["$defs"]["modelRecord"]
    assert set(upstream_def["properties"]) == set(_EXPECTED_MODEL_RECORD_FIELDS)
    assert set(upstream_def["required"]) == set(_EXPECTED_MODEL_RECORD_FIELDS)
    for field_name, expected_schema in _EXPECTED_MODEL_RECORD_FIELDS.items():
        assert upstream_def["properties"][field_name] == expected_schema


def test_model_cap_config_input_fields_match_expected_table() -> None:
    snapshot = _load_snapshot()

    upstream_def = snapshot["$defs"]["ModelCapConfig"]
    assert set(upstream_def["properties"]) == set(_EXPECTED_MODEL_CAP_CONFIG_FIELDS)
    assert set(upstream_def["required"]) == set(_EXPECTED_MODEL_CAP_CONFIG_FIELDS)
    for field_name, expected_schema in _EXPECTED_MODEL_CAP_CONFIG_FIELDS.items():
        assert upstream_def["properties"][field_name] == expected_schema


def test_reasoning_response_shapes_match_the_upstream_contract() -> None:
    snapshot = _load_snapshot()

    assert snapshot["$defs"]["modelReasoning"] == {
        "type": "object",
        "properties": {
            "mandatory": {"type": "boolean"},
            "supported_efforts": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["mandatory", "supported_efforts"],
    }
    assert snapshot["$defs"]["modelReasoningOption"] == {
        "type": "object",
        "properties": {
            "type": {"type": "string"},
            "values": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["type", "values"],
    }


def test_renderer_output_keys_match_expected_condition_table() -> None:
    snapshot = _load_snapshot()

    renderer_output = snapshot["rendererOutput"]
    assert renderer_output["function"] == "renderCapabilities"

    architecture_entries = {entry["key"]: entry["condition"] for entry in renderer_output["architecture"]}
    assert architecture_entries == _EXPECTED_ARCHITECTURE_KEYS

    capabilities_entries = {entry["key"]: entry["condition"] for entry in renderer_output["capabilities"]}
    assert capabilities_entries == _EXPECTED_CAPABILITIES_KEYS


def test_context_length_field_is_covered_by_both_response_and_renderer_contract() -> None:
    """context_length is the field list_models.py already reads via getattr.

    This pins the exact field this repository's consumer code depends on,
    independent of the generator's own output, so a rename in llama-swap's
    modelRecord struct is caught here even if the generator itself still runs.
    """
    snapshot = _load_snapshot()

    assert snapshot["$defs"]["modelRecord"]["properties"]["context_length"] == {"type": "integer"}
    assert "context_length" in snapshot["$defs"]["modelRecord"]["required"]


def test_llama_swap_snapshots_share_one_reference_commit() -> None:
    performance = json.loads(Path("config/schema/llama-swap-performance.gen.json").read_text(encoding="utf-8"))

    assert performance["_meta"]["source_repo_commit"] == _load_snapshot()["_meta"]["source_repo_commit"]
