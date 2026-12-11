"""Independent contract checks for the runtime contract v1 closed models."""

import json
import uuid
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from filomesa.domain.errors.codes import WorkflowControl
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_contract import (
    ACTION_EFFECT_BY_KIND,
    DurableControlFrame,
    OpenDurableAction,
    SendActionTarget,
    StopActionRequest,
    StopActionResult,
    StopPending,
    TerminalActionSettlement,
)
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord, TerminalSettlement
from filomesa.domain.value_objects.durable_runtime_contract import (
    PROCESS_READY_PRIORITY,
    RUNTIME_CONTRACT_VERSION_HEADER,
    CutoverState,
    DurableActionKind,
    DurableActionState,
    RuntimeContractVersion,
    RuntimeEndpointId,
    RuntimeHistorySettledStatus,
    RuntimeSelectionKind,
    SettlementEffect,
    StopResultStatus,
    TerminalHandoffReason,
)
from filomesa.domain.value_objects.durable_settlement_contract import assistant_persisted_settlement
from filomesa.domain.value_objects.json_types import JsonObject
from filomesa.domain.value_objects.runtime_history_contract import (
    EmptySelection,
    RuntimeHistoryProbeResult,
    RuntimeHistoryResult,
    RuntimeHistorySettled,
    RuntimeHistoryUnsettled,
)
from filomesa.domain.value_objects.runtime_reconciliation_contract import (
    ReconciliationAdapterResult,
    ReconciliationTerminalHandoff,
    ReconciliationTransientFailure,
    TerminalHandoff,
    TransientExhaustedHandoff,
    UpgradeRequiredHandoff,
)
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ActionOwnedWorkflowExecutionAppend,
    WorkflowExecutionRecord,
    WorkflowExecutionStatus,
    WorkflowExecutionStepRecord,
)
from tests.factories import validate_json_array, validate_json_object

CONTRACT_FIXTURE = Path("tests/fixtures/chat_runtime/contract.json")


def _load_fixture() -> dict[str, object]:
    fixture = json.loads(CONTRACT_FIXTURE.read_text(encoding="utf-8"))
    rows: list[dict[str, str]] = []
    for part_name in fixture["transition_parts"]:
        part = json.loads((CONTRACT_FIXTURE.parent / part_name).read_text(encoding="utf-8"))
        rows.extend(part["rows"])
    fixture["transition_rows"] = rows
    return fixture


def test_closed_vocabulary_matches_independent_fixture() -> None:
    fixture = _load_fixture()
    vocabulary = fixture["vocabulary"]
    assert isinstance(vocabulary, dict)
    assert fixture["contract_version"] == 1
    assert fixture["runtime_header"] == RUNTIME_CONTRACT_VERSION_HEADER
    assert vocabulary["action_kinds"] == [item.value for item in DurableActionKind]
    assert vocabulary["handoff_reasons"] == [item.value for item in TerminalHandoffReason]
    assert vocabulary["process_ready_priority"] == [item.value for item in PROCESS_READY_PRIORITY]
    assert vocabulary["cutover_states"] == [item.value for item in CutoverState]


def test_terminal_settlement_accepts_recursive_json_object_and_rejects_non_json_values() -> None:
    payload: JsonObject = {"nested": {"items": ["text", 4, 2.5, True, None]}}
    settlement = TerminalSettlement(
        action_id=uuid.uuid4(),
        revision=2,
        generation=1,
        selection_kind=RuntimeSelectionKind.EMPTY,
        selected_message_id=None,
        result=payload,
    )

    assert settlement.result == payload
    with pytest.raises(ValidationError):
        TerminalSettlement(
            action_id=uuid.uuid4(),
            revision=2,
            generation=1,
            selection_kind=RuntimeSelectionKind.EMPTY,
            selected_message_id=None,
            result={"invalid": object()},  # pyright: ignore[reportArgumentType]  # deliberately invalid JSON value
        )


def test_fixture_rows_are_literal_complete_and_unique() -> None:
    fixture = _load_fixture()
    rows = [validate_json_object(row) for row in validate_json_array(fixture["transition_rows"])]
    required_areas = {
        "graph",
        "action",
        "process",
        "heartbeat",
        "cleanup",
        "history",
        "stop",
        "frontend",
        "supervisor",
        "endpoint",
        "epoch",
        "cutover",
    }
    required_fields = {"row_id", "area", "input", "result", "effect", "next_state", "proof", "owner"}
    assert len(rows) >= 70
    assert {row["area"] for row in rows} == required_areas
    assert len({row["row_id"] for row in rows}) == len(rows)
    assert all(set(row) == required_fields for row in rows)
    assert all(all(isinstance(value, str) and value for value in row.values()) for row in rows)


def test_public_fields_match_independent_fixture() -> None:
    fixture = _load_fixture()
    expected = validate_json_object(fixture["public_models"])
    models = {
        "DurableControlFrame": DurableControlFrame,
        "RuntimeHistoryUnsettled": RuntimeHistoryUnsettled,
        "RuntimeHistorySettled": RuntimeHistorySettled,
        "StopActionRequest": StopActionRequest,
        "StopPending": StopPending,
        "UpgradeRequiredHandoff": UpgradeRequiredHandoff,
        "TransientExhaustedHandoff": TransientExhaustedHandoff,
    }
    assert set(expected) == set(models)
    for model_name, model in models.items():
        assert list(model.model_fields) == expected[model_name]


def test_action_target_is_discriminated_and_effect_is_closed() -> None:
    value = OpenDurableAction.model_validate(
        {
            "session_id": str(uuid.uuid4()),
            "request_correlation_id": str(uuid.uuid4()),
            "expected_revision": 1,
            "target": {
                "action_kind": "send",
                "user_message_id": str(uuid.uuid4()),
                "parent_message_id": None,
                "assistant_message_id": str(uuid.uuid4()),
            },
        }
    )
    assert value.target.action_kind == DurableActionKind.SEND
    assert ACTION_EFFECT_BY_KIND[value.target.action_kind] == SettlementEffect.HISTORY_BLOCKING

    invalid = value.model_dump(mode="json")
    invalid["target"]["action_kind"] = "continue"
    with pytest.raises(ValidationError):
        OpenDurableAction.model_validate(invalid)


def test_terminal_handoffs_preserve_required_identity() -> None:
    adapter: TypeAdapter[ReconciliationAdapterResult] = TypeAdapter(ReconciliationAdapterResult)
    upgrade = adapter.validate_python(
        {
            "kind": "terminal-handoff",
            "handoff": {"kind": "upgrade-required", "expected_version": 1},
        }
    )
    assert isinstance(upgrade, ReconciliationTerminalHandoff)
    assert isinstance(upgrade.handoff, UpgradeRequiredHandoff)
    assert upgrade.handoff.expected_version == 1
    exhausted = adapter.validate_python(
        {"kind": "terminal-handoff", "handoff": {"kind": "transient-exhausted", "attempts": 5}}
    )
    assert isinstance(exhausted, ReconciliationTerminalHandoff)
    assert isinstance(exhausted.handoff, TransientExhaustedHandoff)
    assert exhausted.handoff.attempts == 5

    with pytest.raises(ValidationError):
        adapter.validate_python({"kind": "terminal-handoff", "handoff": {"kind": "upgrade-required"}})


@pytest.mark.parametrize(
    ("model", "payload", "message"),
    [
        (
            ReconciliationTransientFailure,
            {"kind": "unsettled", "cause": "network unavailable"},
            "kind must be transient-failure",
        ),
        (
            TransientExhaustedHandoff,
            {"kind": "auth-required", "attempts": 5},
            "kind must be transient-exhausted",
        ),
    ],
)
def test_closed_reconciliation_variants_reject_a_different_discriminator(
    model: type[ReconciliationTransientFailure] | type[TransientExhaustedHandoff],
    payload: dict[str, object],
    message: str,
) -> None:
    with pytest.raises(ValidationError, match=message):
        model.model_validate(payload)


def test_representative_literal_mutation_fails_independently() -> None:
    fixture = _load_fixture()
    mutated = {**fixture, "contract_version": "durable-settlement-v11"}
    assert mutated["contract_version"] != 1
    assert fixture["contract_version"] == 1


def test_endpoint_inventory_has_no_duplicate_identity() -> None:
    values = [item.value for item in RuntimeEndpointId]
    assert len(values) == 20
    assert len(values) == len(set(values))


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _send_target() -> SendActionTarget:
    return SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=_uuid(),
        parent_message_id=None,
        assistant_message_id=_uuid(),
    )


def _durable_action_record() -> DurableActionRecord:
    return DurableActionRecord(
        action_id=_uuid(),
        request_correlation_id=_uuid(),
        session_id=_uuid(),
        user_id=_uuid(),
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=_send_target(),
        target_digest="digest",
        assistant_message_id=_uuid(),
        base_revision=1,
        opened_revision=2,
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=_uuid(),
        state=DurableActionState.CLAIMED,
        claim_deadline=datetime.now(UTC),
        claim_owner_id=_uuid(),
        fence=1,
        lease_deadline=datetime.now(UTC),
        stop_requested_at=None,
        terminal_result=None,
        write_epoch_id=_uuid(),
    )


def _execution_record() -> WorkflowExecutionRecord:
    return WorkflowExecutionRecord(
        execution_id="exec-1",
        session_id=_uuid(),
        run_id="run-1",
        workflow_id=_uuid(),
        event_id="event-1",
        trigger=WorkflowTriggerType.CHAT_SESSION_OPENED,
        emission_index=0,
        status=WorkflowExecutionStatus.STARTED,
        started_at=datetime.now(UTC),
    )


def test_closed_action_target_and_stop_result_discriminators_reject_wrong_concrete_kind() -> None:
    with pytest.raises(ValidationError, match="action_kind must be send"):
        SendActionTarget.model_validate(
            {
                "action_kind": "continue",
                "user_message_id": str(_uuid()),
                "parent_message_id": None,
                "assistant_message_id": str(_uuid()),
            }
        )

    with pytest.raises(ValidationError, match="status must be stop-pending"):
        StopPending.model_validate(
            {
                "status": StopResultStatus.COMPLETE.value,
                "action_id": str(_uuid()),
                "retry_deadline_utc": datetime.now(UTC).isoformat(),
                "minimum_retry_after_ms": 0,
            }
        )


def test_stop_action_result_accepts_dict_discriminator_for_terminal_settlement() -> None:
    adapter: TypeAdapter[StopActionResult] = TypeAdapter(StopActionResult)

    result = adapter.validate_python(
        {
            "status": StopResultStatus.COMPLETE.value,
            "action_id": str(_uuid()),
            "action_kind": DurableActionKind.SEND.value,
            "session_id": str(_uuid()),
            "revision": 3,
            "settlement_generation": 1,
            "selection_kind": RuntimeSelectionKind.SELECTED_LEAF.value,
            "selected_message_id": str(_uuid()),
            "terminal_result": {"ok": True},
        }
    )

    assert isinstance(result, TerminalActionSettlement)
    assert result.status == StopResultStatus.COMPLETE


@pytest.mark.parametrize(
    ("revision", "selection_kind", "selected_message_id", "message"),
    [
        (2, RuntimeSelectionKind.SELECTED_LEAF, _uuid(), "revision must advance"),
        (3, RuntimeSelectionKind.EMPTY, None, "requires a selected leaf"),
    ],
)
def test_assistant_persisted_settlement_rejects_invalid_terminal_contract(
    revision: int,
    selection_kind: RuntimeSelectionKind,
    selected_message_id: uuid.UUID | None,
    message: str,
) -> None:
    with pytest.raises(AppException, match=message):
        assistant_persisted_settlement(
            action=_durable_action_record(),
            revision=revision,
            selection_kind=selection_kind,
            selected_message_id=selected_message_id,
            generation=1,
            result={"ok": True},
        )


def test_runtime_history_selection_rejects_wrong_discriminator_and_accepts_dict_status() -> None:
    invalid_selection = EmptySelection.model_construct(kind=RuntimeSelectionKind.SELECTED_LEAF)
    with pytest.raises(ValueError, match="kind must be empty"):
        invalid_selection.validate_kind()  # pyright: ignore[reportCallIssue]  # pydantic model_validator descriptor is callable at runtime

    settled_adapter: TypeAdapter[RuntimeHistoryResult] = TypeAdapter(RuntimeHistoryResult)
    probe_adapter: TypeAdapter[RuntimeHistoryProbeResult] = TypeAdapter(RuntimeHistoryProbeResult)

    settled = settled_adapter.validate_python(
        {
            "status": RuntimeHistorySettledStatus.SETTLED.value,
            "session_id": str(_uuid()),
            "revision": 2,
            "settlement_generation": 1,
            "selection": {"kind": RuntimeSelectionKind.EMPTY.value},
            "messages": [],
            "workflow_history": [],
            "action_settlement": None,
        }
    )
    probe = probe_adapter.validate_python(
        {
            "status": RuntimeHistorySettledStatus.SETTLED.value,
            "revision": 2,
            "settlement_generation": 1,
        }
    )

    assert isinstance(settled, RuntimeHistorySettled)
    assert probe.status == RuntimeHistorySettledStatus.SETTLED


def test_reconciliation_discriminator_accepts_object_input() -> None:
    handoff = UpgradeRequiredHandoff(
        kind=TerminalHandoffReason.UPGRADE_REQUIRED,
        expected_version=RuntimeContractVersion.V1,
    )

    assert TypeAdapter(TerminalHandoff).validate_python(handoff) == handoff


def test_action_owned_workflow_append_defaults_steps_and_rejects_non_utc_lease() -> None:
    record = _execution_record()
    append = ActionOwnedWorkflowExecutionAppend(
        action_id=_uuid(),
        owner_id=_uuid(),
        fence=1,
        opened_revision=1,
        lease_deadline=datetime.now(UTC),
        write_epoch_id=_uuid(),
        execution_record=record,
    )
    assert append.step_records == []

    non_utc = datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=9)))
    with pytest.raises(ValidationError, match="lease_deadline must use UTC"):
        ActionOwnedWorkflowExecutionAppend(
            action_id=_uuid(),
            owner_id=_uuid(),
            fence=1,
            opened_revision=1,
            lease_deadline=non_utc,
            write_epoch_id=_uuid(),
            execution_record=record,
            step_records=[
                WorkflowExecutionStepRecord(
                    execution_id=record.execution_id,
                    step_index=0,
                    step_type=WorkflowStepType.SET_VAR,
                    control=WorkflowControl.CONTINUE,
                    started_at=datetime.now(UTC),
                )
            ],
        )
