"""Tests for load_workflow_definition and load_workflow_definitions functions."""

import json
from pathlib import Path
from types import MappingProxyType

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.workflow_definition import (
    load_workflow_definition,
    load_workflow_definitions,
)
from tests.unit.domain.value_objects.conftest import minimal_event as _minimal_event
from tests.unit.domain.value_objects.conftest import minimal_workflow_definition as _minimal_workflow_definition

# ---------------------------------------------------------------------------
# load_workflow_definition
# ---------------------------------------------------------------------------


def test_reject_schema_version_1() -> None:
    definition = _minimal_workflow_definition()
    definition["schema_version"] = 1

    with pytest.raises(AppException, match="Unsupported workflow schema_version=1"):
        load_workflow_definition(definition)


def test_reject_schema_version_3_and_accept_schema_version_4_fixture() -> None:
    legacy_definition = _minimal_workflow_definition()
    legacy_definition["schema_version"] = 3
    with pytest.raises(AppException, match="Unsupported workflow schema_version=3"):
        load_workflow_definition(legacy_definition)

    workflow = load_workflow_definition(_minimal_workflow_definition())
    assert workflow.schema_version == 4


def test_load_rejects_non_mapping_definition() -> None:
    with pytest.raises(AppException, match="Workflow definition must be an object"):
        load_workflow_definition(["not", "a", "mapping"])


def test_load_accepts_read_only_string_keyed_mapping() -> None:
    definition = MappingProxyType(_minimal_workflow_definition())

    workflow = load_workflow_definition(definition)

    assert workflow.name == "Apply params"


def test_load_rejects_non_string_keys() -> None:
    invalid_definition: dict[object, object] = {
        "schema_version": 4,
        "id": "00000000-0000-4000-8000-000000000001",
        "name": "Apply params",
        "enabled": True,
        "events": [_minimal_event()],
        1: "non-string-key",
    }

    with pytest.raises(AppException, match="Workflow definition keys must be strings"):
        load_workflow_definition(invalid_definition)


def test_load_rejects_missing_schema_version() -> None:
    definition = _minimal_workflow_definition()
    definition.pop("schema_version")

    with pytest.raises(AppException, match="schema_version is required"):
        load_workflow_definition(definition)


def test_load_rejects_non_integer_schema_version() -> None:
    definition = _minimal_workflow_definition()
    definition["schema_version"] = "3"

    with pytest.raises(AppException, match="schema_version must be an integer"):
        load_workflow_definition(definition)


def test_load_rejects_bool_schema_version() -> None:
    definition = _minimal_workflow_definition()
    definition["schema_version"] = False

    with pytest.raises(AppException, match="schema_version must be an integer"):
        load_workflow_definition(definition)


def test_load_shared_minimal_workflow_fixture_round_trips_as_json_contract() -> None:
    fixture_path = (
        Path(__file__).resolve().parents[4]
        / "frontend"
        / "src"
        / "features"
        / "chat"
        / "automation"
        / "__fixtures__"
        / "minimal_workflow.json"
    )
    raw_definition = json.loads(fixture_path.read_text(encoding="utf-8"))

    workflow = load_workflow_definition(raw_definition)
    dumped = workflow.model_dump(mode="json")
    reloaded = load_workflow_definition(dumped)

    assert dumped["schema_version"] == 4
    assert dumped["events"][0]["trigger"] == raw_definition["events"][0]["trigger"]
    assert dumped["events"][0]["steps"][0]["type"] == raw_definition["events"][0]["steps"][0]["type"]
    assert reloaded == workflow


# ---------------------------------------------------------------------------
# load_workflow_definitions
# ---------------------------------------------------------------------------


def test_bulk_load_accepts_empty_definitions() -> None:
    assert load_workflow_definitions([]) == []


def test_reject_duplicated_workflow_id_on_bulk_load() -> None:
    first = _minimal_workflow_definition()
    second = _minimal_workflow_definition()

    with pytest.raises(AppException, match="Duplicated workflow id"):
        load_workflow_definitions([first, second])


def test_bulk_load_rejects_unsupported_schema_version() -> None:
    v1_definition = _minimal_workflow_definition()
    v1_definition["schema_version"] = 1

    with pytest.raises(AppException, match="Unsupported workflow schema_version=1"):
        load_workflow_definitions([v1_definition])
