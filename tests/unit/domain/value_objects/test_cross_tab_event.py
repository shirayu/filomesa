"""Independent contract checks for the cross-tab event closed vocabulary."""

import hashlib
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.cross_tab_event import (
    ChatSessionChangedMutation,
    ChatSessionGenerationPhase,
    CrossTabEventType,
)

FIXTURE_PATH = Path("tests/fixtures/cross_tab_event/wire-vocabulary.json")
GENERATION_STATE_FIXTURE_PATH = Path("tests/fixtures/cross_tab_event/generation-state-contract.json")
LIFECYCLE_PATH_KINDS = {"phase", "clear", "non-effect"}


class WireVocabularyFixture(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str
    note: str
    cross_tab_event_type: dict[str, str]
    chat_session_changed_mutation: dict[str, str]
    producers: list[str]
    subscribers: list[str]


class GenerationStateLifecycleRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str
    kind: str
    description: str


class GenerationStateContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str
    note: str
    pre_migration_fixture_path: str
    pre_migration_fixture_sha256: str
    cross_tab_event_type_additions: dict[str, str]
    chat_session_generation_phase: dict[str, str]
    generation_state_payload_fields: list[str]
    producers: list[str]
    subscribers: list[str]
    lifecycle_paths: list[GenerationStateLifecycleRow]


def _load_wire_vocabulary() -> WireVocabularyFixture:
    return WireVocabularyFixture.model_validate_json(FIXTURE_PATH.read_text(encoding="utf-8"))


def _load_generation_state_contract() -> GenerationStateContract:
    return GenerationStateContract.model_validate_json(GENERATION_STATE_FIXTURE_PATH.read_text(encoding="utf-8"))


def test_cross_tab_event_type_keeps_every_frozen_wire_vocabulary_entry() -> None:
    expected = _load_wire_vocabulary().cross_tab_event_type
    current = {item.name: item.value for item in CrossTabEventType}
    assert expected.items() <= current.items()


def test_chat_session_changed_mutation_matches_frozen_wire_vocabulary() -> None:
    expected = _load_wire_vocabulary().chat_session_changed_mutation
    assert {item.name: item.value for item in ChatSessionChangedMutation} == expected


def test_frozen_wire_vocabulary_identity_is_unchanged() -> None:
    additive = _load_generation_state_contract()
    assert Path(additive.pre_migration_fixture_path) == FIXTURE_PATH
    digest = hashlib.sha256(FIXTURE_PATH.read_bytes()).hexdigest()
    assert digest == additive.pre_migration_fixture_sha256


def test_generation_state_additions_are_disjoint_from_frozen_vocabulary() -> None:
    frozen = _load_wire_vocabulary()
    additive = _load_generation_state_contract()
    assert additive.cross_tab_event_type_additions
    assert not set(frozen.cross_tab_event_type.values()).intersection(additive.cross_tab_event_type_additions.values())
    assert additive.chat_session_generation_phase
    assert not set(frozen.chat_session_changed_mutation.values()).intersection(
        additive.chat_session_generation_phase.values()
    )


def test_generation_state_fixture_rows_are_closed_and_unique() -> None:
    additive = _load_generation_state_contract()
    payload_fields = additive.generation_state_payload_fields
    assert payload_fields == sorted(payload_fields)
    assert set(payload_fields) == {"sessionId", "episodeId", "phase"}
    assert additive.lifecycle_paths
    slugs = [row.slug for row in additive.lifecycle_paths]
    assert len(slugs) == len(set(slugs))
    for row in additive.lifecycle_paths:
        assert row.kind in LIFECYCLE_PATH_KINDS
        assert row.description.strip()
    assert additive.producers
    assert additive.subscribers
    assert not set(additive.producers).intersection(additive.subscribers)


def test_cross_tab_event_type_matches_union_of_frozen_and_additive_rows() -> None:
    frozen_events = _load_wire_vocabulary().cross_tab_event_type
    additions = _load_generation_state_contract().cross_tab_event_type_additions
    union = frozen_events | additions
    assert {item.name: item.value for item in CrossTabEventType} == union
    assert set(union.values()) == {item.value for item in CrossTabEventType}


def test_chat_session_generation_phase_matches_additive_rows() -> None:
    expected = _load_generation_state_contract().chat_session_generation_phase
    assert {item.name: item.value for item in ChatSessionGenerationPhase} == expected
