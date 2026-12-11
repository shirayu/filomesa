"""Conversions between durable action domain records and database models."""

from typing import Any, cast

from pydantic import TypeAdapter

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_contract import DurableActionTarget
from filomesa.domain.value_objects.durable_action_state import (
    DurableActionBinding,
    DurableActionRecord,
    SessionSettlementRecord,
)
from filomesa.domain.value_objects.durable_action_target import (
    canonical_action_target,
    durable_action_target_digest,
)
from filomesa.infrastructure.database.durable_runtime_models import (
    ChatSessionSettlementModel,
    DurableChatActionModel,
)

_TARGET_ADAPTER: TypeAdapter[DurableActionTarget] = TypeAdapter(DurableActionTarget)  # pyright: ignore[reportGeneralTypeIssues]  # Annotated discriminated union alias


def action_values(action: DurableActionBinding) -> dict[str, Any]:
    target = canonical_action_target(action.target)
    digest = durable_action_target_digest(action.target)
    if digest != action.target_digest:
        raise ValueError("Durable action target digest mismatch")
    values = action.model_dump(mode="python")
    values["id"] = values.pop("action_id")
    values["settlement_effect"] = values.pop("effect")
    values["target"] = target
    return values


def to_action_record(model: DurableChatActionModel) -> DurableActionRecord:
    target = _TARGET_ADAPTER.validate_python(model.target)
    digest = durable_action_target_digest(target)
    if digest != model.target_digest:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "Persisted durable action target digest mismatch",
        )
    return DurableActionRecord(
        action_id=model.id,
        request_correlation_id=model.request_correlation_id,
        session_id=model.session_id,
        user_id=model.user_id,
        kind=model.kind,
        effect=model.settlement_effect,
        target=target,
        target_digest=model.target_digest,
        assistant_message_id=model.assistant_message_id,
        base_revision=model.base_revision,
        opened_revision=model.opened_revision,
        fallback_selection_kind=model.fallback_selection_kind,
        fallback_message_id=model.fallback_message_id,
        state=model.state,
        claim_deadline=model.claim_deadline,
        claim_owner_id=model.claim_owner_id,
        fence=model.fence,
        lease_deadline=model.lease_deadline,
        stop_requested_at=model.stop_requested_at,
        terminal_result=model.terminal_result,
        write_epoch_id=model.write_epoch_id,
    )


def to_settlement_record(model: ChatSessionSettlementModel) -> SessionSettlementRecord:
    return SessionSettlementRecord(
        session_id=model.session_id,
        status=model.status,
        settled_revision=model.settled_revision,
        settlement_generation=model.settlement_generation,
        selection_kind=model.selection_kind,
        selected_message_id=model.selected_message_id,
        settled_action_id=model.settled_action_id,
        updated_at=model.updated_at,
    )


def affected_rows(result: object) -> int:
    return cast(int, cast(Any, result).rowcount)
