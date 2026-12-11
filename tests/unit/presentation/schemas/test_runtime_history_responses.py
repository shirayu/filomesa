"""Tests for the runtime history presentation response schemas."""

from __future__ import annotations

import uuid

from pydantic import TypeAdapter

from filomesa.domain.value_objects.durable_runtime_contract import (
    EmptyRuntimeSelectionKind,
    RuntimeHistorySettledStatus,
    RuntimeHistoryUnsettledStatus,
)
from filomesa.domain.value_objects.runtime_history_contract import EmptySelection
from filomesa.presentation.schemas.responses.runtime_history import (
    RuntimeHistoryResultResponse,
    RuntimeHistorySettledResponse,
)
from tests.factories import make_session_revision, make_settlement_generation


def test_runtime_history_result_response_discriminates_settled_dict_input() -> None:
    """The Discriminator's dict branch (_history_status) is exercised by raw-dict validation,
    matching the domain-level RuntimeHistoryResult discriminator's own dict-branch coverage.
    """
    adapter: TypeAdapter[RuntimeHistoryResultResponse] = TypeAdapter(RuntimeHistoryResultResponse)

    result = adapter.validate_python(
        {
            "status": RuntimeHistorySettledStatus.SETTLED.value,
            "session_id": str(uuid.uuid4()),
            "revision": 2,
            "settlement_generation": 1,
            "selection": {"kind": "empty"},
            "messages": [],
            "workflow_history": [],
            "action_settlement": None,
        }
    )

    assert isinstance(result, RuntimeHistorySettledResponse)
    assert result.messages == ()


def test_runtime_history_result_response_discriminates_unsettled_dict_input() -> None:
    adapter: TypeAdapter[RuntimeHistoryResultResponse] = TypeAdapter(RuntimeHistoryResultResponse)

    result = adapter.validate_python(
        {
            "status": RuntimeHistoryUnsettledStatus.UNSETTLED.value,
            "session_id": str(uuid.uuid4()),
            "retry_deadline_utc": "2026-01-01T00:00:00Z",
            "minimum_retry_after_ms": 0,
        }
    )

    assert result.status == RuntimeHistoryUnsettledStatus.UNSETTLED


def test_runtime_history_result_response_discriminates_already_constructed_instance() -> None:
    """Re-validating a constructed model exercises the discriminator's non-dict (getattr) branch,
    distinct from the FastAPI/raw-dict path covered above.
    """
    adapter: TypeAdapter[RuntimeHistoryResultResponse] = TypeAdapter(RuntimeHistoryResultResponse)
    settled = RuntimeHistorySettledResponse(
        status=RuntimeHistorySettledStatus.SETTLED,
        session_id=uuid.uuid4(),
        revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(1),
        selection=EmptySelection(kind=EmptyRuntimeSelectionKind.EMPTY),
        messages=(),
        workflow_history=(),
    )

    result = adapter.validate_python(settled)

    assert result is settled
