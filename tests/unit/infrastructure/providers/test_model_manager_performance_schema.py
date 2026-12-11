"""Schema drift tests for the llama-swap /api/performance parser contract.

The snapshot (config/schema/llama-swap-performance.gen.json) is generated from llama-swap's Go
source. The expectations below are written by hand so that a change in either the snapshot or the
parser models is caught instead of being re-derived from the parser.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from filomesa.infrastructure.providers import performance_stats
from filomesa.infrastructure.providers.performance_stats import _Device, _PerformanceEnvelope, _Series

_SNAPSHOT_PATH = Path("config/schema/llama-swap-performance.gen.json")

# model, snapshot $defs name, {field: (json type, upstream_required, parser_required, array item type or $ref)}
_FIELD_CONTRACTS: tuple[tuple[type[BaseModel], str, dict[str, tuple[str, bool, bool, str | None]]], ...] = (
    (
        _Device,
        "apiPerfDev",
        {
            "id": ("string", True, True, None),
            "kind": ("string", True, True, None),
            "index": ("integer", True, False, None),
            "name": ("string", True, False, None),
        },
    ),
    (
        _Series,
        "apiPerfLine",
        {
            "device": ("string", True, True, None),
            "metric": ("string", True, True, None),
            "t": ("array", True, True, "integer"),
            "v": ("array", True, True, "number"),
        },
    ),
    (
        _PerformanceEnvelope,
        "apiPerformance",
        {
            "enabled": ("boolean", True, True, None),
            "now": ("integer", True, True, None),
            "devices": ("array", True, True, "#/$defs/apiPerfDev"),
            "series": ("array", True, True, "#/$defs/apiPerfLine"),
            "waitingForModel": ("array", True, False, "string"),
        },
    ),
)

# Units the parser reads without conversion (bytes, percent, celsius, watts).
_REQUIRED_UNITS = {"bytes", "celsius", "percent", "watts"}


def _load_snapshot() -> dict[str, Any]:
    return json.loads(_SNAPSHOT_PATH.read_text(encoding="utf-8"))


def _item_descriptor(schema: dict[str, Any]) -> str:
    return schema["$ref"] if "$ref" in schema else schema["type"]


def test_snapshot_response_structs_match_parser_models() -> None:
    snapshot = _load_snapshot()

    for model, def_name, contracts in _FIELD_CONTRACTS:
        upstream = snapshot["$defs"][def_name]
        parser_schema = model.model_json_schema(mode="validation", by_alias=True)
        parser_required = set(parser_schema.get("required", []))

        for field, (json_type, upstream_required, model_required, item) in contracts.items():
            upstream_property = upstream["properties"][field]
            parser_property = parser_schema["properties"][field]

            assert upstream_property["type"] == json_type, (def_name, field)
            assert parser_property["type"] == json_type, (def_name, field)
            assert (field in upstream["required"]) is upstream_required, (def_name, field)
            assert (field in parser_required) is model_required, (def_name, field)
            if item is not None:
                assert _item_descriptor(upstream_property["items"]) == item, (def_name, field)
                assert _item_descriptor(parser_property["items"]) in {item, _parser_ref(item)}, (def_name, field)


def _parser_ref(snapshot_ref: str) -> str:
    """Parser models carry underscore-prefixed names; map a snapshot $ref to the parser's counterpart."""
    return {"#/$defs/apiPerfDev": "#/$defs/_Device", "#/$defs/apiPerfLine": "#/$defs/_Series"}.get(
        snapshot_ref, snapshot_ref
    )


def test_every_metric_the_parser_reads_exists_in_the_snapshot() -> None:
    snapshot = _load_snapshot()
    consumed = {value for name, value in vars(performance_stats).items() if name.startswith("_METRIC_")}

    assert consumed, "parser declares no consumed metrics"
    assert consumed <= set(snapshot["metric_names"])


def test_snapshot_still_offers_the_units_the_parser_assumes() -> None:
    assert _REQUIRED_UNITS <= set(_load_snapshot()["unit_names"])


def test_snapshot_pins_the_reference_checkout_identity() -> None:
    meta = _load_snapshot()["_meta"]

    assert meta["source_files"] == {"response": "internal/server/perf.go", "metrics": "internal/perf/perf.go"}
    assert len(meta["source_repo_commit"]) == 40
