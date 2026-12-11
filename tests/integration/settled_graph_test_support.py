"""Setup helpers for normal settled graph mutation integration tests."""

from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.durable_runtime_contract import RuntimeHistoryStatus, RuntimeSelectionKind
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision, SettlementGeneration
from filomesa.infrastructure.database.durable_runtime_models import ChatSessionSettlementModel


async def add_selected_settlement(
    db_session: AsyncSession,
    *,
    session_id: SessionId,
    selected_message_id: MessageId,
    revision: SessionRevision = 1,
    generation: SettlementGeneration = 1,
) -> None:
    """Persist one selected-leaf settlement after its message fixture exists."""
    db_session.add(
        ChatSessionSettlementModel(
            session_id=session_id,
            status=RuntimeHistoryStatus.SETTLED,
            settled_revision=revision,
            settlement_generation=generation,
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=selected_message_id,
        )
    )
    await db_session.flush()
