"""Independent durable action proof inventories for durable action binding tests."""

import json
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind

ACTION_BINDING_FIELDS_PATH = Path(__file__).parent / "fixtures" / "durable_action_binding" / "action-fields.json"


class ActionBindingFieldRow(BaseModel):
    """A durable-action record field covered by a binding proof."""

    model_config = ConfigDict(extra="forbid")

    record_field: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    proof_key: str = Field(min_length=1)


class ActionBindingFieldDocument(BaseModel):
    """The owner-side field contract consumed by durable action proof tests."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(pattern=r"^1$")
    fields: list[ActionBindingFieldRow] = Field(min_length=1)


class DurableActionProofCase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    proof_key: str = Field(min_length=1)
    record_field: str = Field(min_length=1)
    round_trip: bool = False
    retry_mutation: bool = False
    mapper_projection: bool = False
    new_id_uniqueness: bool = False

    @model_validator(mode="after")
    def require_a_proof_shape(self) -> Self:
        if not (self.round_trip or self.retry_mutation or self.mapper_projection or self.new_id_uniqueness):
            raise ValueError("proof case must declare at least one proof shape")
        return self


def load_action_binding_fields(path: Path = ACTION_BINDING_FIELDS_PATH) -> ActionBindingFieldDocument:
    return ActionBindingFieldDocument.model_validate(json.loads(path.read_text(encoding="utf-8")))


def action_binding_field_rows(
    inventory: ActionBindingFieldDocument | None = None,
) -> tuple[ActionBindingFieldRow, ...]:
    document = inventory or load_action_binding_fields()
    return tuple(document.fields)


IMPLEMENTED_BINDING_PROOF_CASES: tuple[DurableActionProofCase, ...] = (
    DurableActionProofCase(
        proof_key="binding.action-id",
        record_field="action_id",
        round_trip=True,
        mapper_projection=True,
    ),
    DurableActionProofCase(
        proof_key="binding.correlation",
        record_field="request_correlation_id",
        round_trip=True,
        retry_mutation=True,
        mapper_projection=True,
    ),
    DurableActionProofCase(
        proof_key="binding.session",
        record_field="session_id",
        round_trip=True,
        retry_mutation=True,
        mapper_projection=True,
    ),
    DurableActionProofCase(
        proof_key="binding.user",
        record_field="user_id",
        round_trip=True,
        retry_mutation=True,
        mapper_projection=True,
    ),
    DurableActionProofCase(
        proof_key="binding.kind",
        record_field="kind",
        round_trip=True,
        retry_mutation=True,
        mapper_projection=True,
    ),
    DurableActionProofCase(
        proof_key="binding.effect",
        record_field="effect",
        round_trip=True,
        retry_mutation=True,
        mapper_projection=True,
    ),
    DurableActionProofCase(
        proof_key="binding.target",
        record_field="target",
        round_trip=True,
        retry_mutation=True,
        mapper_projection=True,
    ),
    DurableActionProofCase(
        proof_key="binding.target-digest",
        record_field="target_digest",
        round_trip=True,
        retry_mutation=True,
        mapper_projection=True,
    ),
    DurableActionProofCase(
        proof_key="binding.new-id",
        record_field="assistant_message_id",
        round_trip=True,
        retry_mutation=True,
        mapper_projection=True,
        new_id_uniqueness=True,
    ),
    DurableActionProofCase(
        proof_key="binding.base-revision",
        record_field="base_revision",
        round_trip=True,
        retry_mutation=True,
        mapper_projection=True,
    ),
    DurableActionProofCase(
        proof_key="binding.opened-revision",
        record_field="opened_revision",
        round_trip=True,
        retry_mutation=True,
        mapper_projection=True,
    ),
    DurableActionProofCase(
        proof_key="binding.fallback-selection-kind",
        record_field="fallback_selection_kind",
        round_trip=True,
        retry_mutation=True,
        mapper_projection=True,
    ),
    DurableActionProofCase(
        proof_key="binding.fallback-message",
        record_field="fallback_message_id",
        round_trip=True,
        retry_mutation=True,
        mapper_projection=True,
    ),
)

ALL_DURABLE_ACTION_KINDS: tuple[DurableActionKind, ...] = (
    DurableActionKind.SEND,
    DurableActionKind.EDIT_SUBMIT,
    DurableActionKind.RESEND,
    DurableActionKind.REGENERATE,
    DurableActionKind.CONTINUE,
)

BINDING_RETRY_MUTATION_FIELDS: tuple[str, ...] = tuple(
    proof.record_field for proof in IMPLEMENTED_BINDING_PROOF_CASES if proof.retry_mutation
)

ADMISSION_NON_EFFECT_SURFACES: tuple[str, ...] = (
    "durable action row",
    "settlement header",
    "message graph",
    "session revision",
)


def _duplicates(values: list[str]) -> set[str]:
    seen: set[str] = set()
    return {value for value in values if value in seen or seen.add(value) is not None}


def binding_proof_coverage_issues(
    *,
    inventory: ActionBindingFieldDocument | None = None,
    proof_cases: tuple[DurableActionProofCase, ...] = IMPLEMENTED_BINDING_PROOF_CASES,
) -> list[str]:
    document = inventory or load_action_binding_fields()
    owned_rows = action_binding_field_rows(document)
    issues: list[str] = []

    inventory_proofs = [row.proof_key for row in document.fields]
    if duplicates := _duplicates(inventory_proofs):
        issues.append(f"duplicate inventory proof ids: {sorted(duplicates)}")

    implemented_proofs = [case.proof_key for case in proof_cases]
    if duplicates := _duplicates(implemented_proofs):
        issues.append(f"duplicate implemented proof ids: {sorted(duplicates)}")

    owned_by_proof = {row.proof_key: row for row in owned_rows}
    all_by_proof = {row.proof_key: row for row in document.fields}
    actual_proofs = set(implemented_proofs)
    expected_proofs = set(owned_by_proof)

    missing = sorted(expected_proofs - actual_proofs)
    if missing:
        issues.append(f"missing implemented proof ids: {missing}")

    unknown = sorted(proof for proof in actual_proofs if proof not in all_by_proof)
    if unknown:
        issues.append(f"unknown implemented proof ids: {unknown}")

    for proof in proof_cases:
        row = owned_by_proof.get(proof.proof_key)
        if row is not None and row.record_field != proof.record_field:
            issues.append(
                f"proof field mismatch: {proof.proof_key} expected {row.record_field}, got {proof.record_field}"
            )

    mapper_missing = sorted(
        proof.proof_key for proof in proof_cases if proof.proof_key in expected_proofs and not proof.mapper_projection
    )
    if mapper_missing:
        issues.append(f"missing mapper projection proof ids: {mapper_missing}")

    round_trip_missing = sorted(
        proof.proof_key for proof in proof_cases if proof.proof_key in expected_proofs and not proof.round_trip
    )
    if round_trip_missing:
        issues.append(f"missing round-trip proof ids: {round_trip_missing}")

    return issues


def db_value_key_for_record_field(record_field: str) -> str:
    if record_field == "action_id":
        return "id"
    if record_field == "effect":
        return "settlement_effect"
    return record_field


OWNED_BINDING_RECORD_FIELDS: tuple[str, ...] = tuple(row.record_field for row in action_binding_field_rows())

OWNED_BINDING_DB_VALUE_KEYS: tuple[str, ...] = tuple(
    db_value_key_for_record_field(record_field) for record_field in OWNED_BINDING_RECORD_FIELDS
)
