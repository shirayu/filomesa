"""Runtime history response schemas.

Mirrors filomesa.domain.value_objects.runtime_history_contract, replacing the raw
domain ChatMessage payload with ChatMessageResponse so media parts carry stable
display/full/download URLs, matching every other message-bearing response.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Discriminator, Tag, TypeAdapter

from filomesa.domain.value_objects.durable_runtime_contract import RuntimeHistoryStatus
from filomesa.domain.value_objects.identifiers import SessionId, SessionRevision, SettlementGeneration
from filomesa.domain.value_objects.runtime_history_contract import (
    RuntimeHistoryActionSettlement,
    RuntimeHistorySettledStatus,
    RuntimeHistoryUnsettled,
    RuntimeSelection,
    RuntimeWorkflowHistory,
)
from filomesa.presentation.schemas.responses.chat import ChatMessageResponse

_DISCRIMINATOR_PAYLOAD: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])


class RuntimeHistorySettledResponse(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: RuntimeHistorySettledStatus
    session_id: SessionId
    revision: SessionRevision
    settlement_generation: SettlementGeneration
    selection: RuntimeSelection
    messages: tuple[ChatMessageResponse, ...]
    workflow_history: tuple[RuntimeWorkflowHistory, ...]
    action_settlement: RuntimeHistoryActionSettlement | None = None


def _history_status(value: object) -> str:
    if isinstance(value, dict):
        return str(_DISCRIMINATOR_PAYLOAD.validate_python(value).get("status", ""))
    return str(getattr(value, "status", ""))


RuntimeHistoryResultResponse = Annotated[
    Annotated[RuntimeHistoryUnsettled, Tag(RuntimeHistoryStatus.UNSETTLED)]
    | Annotated[RuntimeHistorySettledResponse, Tag(RuntimeHistoryStatus.SETTLED)],
    Discriminator(_history_status),
]
