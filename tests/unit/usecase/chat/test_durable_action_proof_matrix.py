"""Proof matrix coverage for the durable action binding inventory."""

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.infrastructure.database.repositories.durable_action_conversion import action_values
from tests.durable_action_proof_matrix import (
    BINDING_RETRY_MUTATION_FIELDS,
    IMPLEMENTED_BINDING_PROOF_CASES,
    OWNED_BINDING_DB_VALUE_KEYS,
    ActionBindingFieldDocument,
    ActionBindingFieldRow,
    DurableActionProofCase,
    action_binding_field_rows,
    binding_proof_coverage_issues,
    load_action_binding_fields,
)
from tests.factories import (
    make_session_revision,
)


def _send_action_record() -> DurableActionRecord:
    target = SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=uuid.uuid4(),
        parent_message_id=None,
        assistant_message_id=uuid.uuid4(),
    )
    target_digest = hashlib.sha256(
        json.dumps(target.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    now = datetime.now(UTC)
    return DurableActionRecord(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=target,
        target_digest=target_digest,
        assistant_message_id=target.assistant_message_id,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(2),
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=target.user_message_id,
        state=DurableActionState.OPEN,
        claim_deadline=now + timedelta(seconds=10),
        claim_owner_id=None,
        fence=None,
        lease_deadline=None,
        stop_requested_at=None,
        terminal_result=None,
        write_epoch_id=None,
    )


def _document_with_fields(fields: tuple[ActionBindingFieldRow, ...]) -> ActionBindingFieldDocument:
    return ActionBindingFieldDocument(schema_version="1", fields=list(fields))


def test_binding_proof_cases_exactly_cover_owned_inventory_proof_keys() -> None:
    assert binding_proof_coverage_issues() == []


def test_retry_mutation_fields_are_derived_from_inventory_backed_proof_cases() -> None:
    retry_fields = {proof.record_field for proof in IMPLEMENTED_BINDING_PROOF_CASES if proof.retry_mutation}

    assert set(BINDING_RETRY_MUTATION_FIELDS) == retry_fields
    assert "action_id" not in retry_fields


@pytest.mark.parametrize(
    ("proof_cases", "expected_issue"),
    (
        (
            IMPLEMENTED_BINDING_PROOF_CASES[1:],
            "missing implemented proof ids",
        ),
        (
            IMPLEMENTED_BINDING_PROOF_CASES
            + (
                DurableActionProofCase(
                    proof_key="binding.unknown",
                    record_field="unknown_field",
                    round_trip=True,
                    mapper_projection=True,
                ),
            ),
            "unknown implemented proof ids",
        ),
        (
            IMPLEMENTED_BINDING_PROOF_CASES + (IMPLEMENTED_BINDING_PROOF_CASES[0],),
            "duplicate implemented proof ids",
        ),
        (
            IMPLEMENTED_BINDING_PROOF_CASES
            + (
                DurableActionProofCase(
                    proof_key="lifecycle.state",
                    record_field="state",
                    round_trip=True,
                    mapper_projection=True,
                ),
            ),
            "unknown implemented proof ids",
        ),
        (
            tuple(
                proof.model_copy(update={"mapper_projection": False})
                if proof.proof_key == "binding.target-digest"
                else proof
                for proof in IMPLEMENTED_BINDING_PROOF_CASES
            ),
            "missing mapper projection proof ids",
        ),
    ),
)
def test_binding_proof_coverage_rejects_proof_case_mutations(
    proof_cases: tuple[DurableActionProofCase, ...],
    expected_issue: str,
) -> None:
    issues = binding_proof_coverage_issues(proof_cases=proof_cases)

    assert any(expected_issue in issue for issue in issues)


def test_binding_proof_coverage_rejects_duplicate_inventory_proof_keys() -> None:
    inventory = load_action_binding_fields()
    rows = action_binding_field_rows(inventory)
    duplicated = rows[1].model_copy(update={"proof_key": rows[0].proof_key})
    mutated = _document_with_fields((duplicated, *inventory.fields))

    issues = binding_proof_coverage_issues(inventory=mutated)

    assert any("duplicate inventory proof ids" in issue for issue in issues)


def test_action_values_mapper_projects_all_owned_binding_fields_from_inventory() -> None:
    values = action_values(_send_action_record())

    for db_key in OWNED_BINDING_DB_VALUE_KEYS:
        assert db_key in values
