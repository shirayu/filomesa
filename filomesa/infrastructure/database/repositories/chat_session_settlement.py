"""Settlement initialization for newly persisted chat sessions."""

from typing import Any, cast

from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.durable_runtime_contract import (
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
)
from filomesa.domain.value_objects.durable_settlement_contract import SettledGraphSelection
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision
from filomesa.infrastructure.database.durable_runtime_models import ChatSessionSettlementModel
from filomesa.infrastructure.database.integrity_error_classification import classify_integrity_error
from filomesa.infrastructure.database.repositories.durable_action_conversion import affected_rows

_SETTLEMENT_SESSION_ID = cast(Any, ChatSessionSettlementModel.session_id)
_SETTLEMENT_STATUS = cast(Any, ChatSessionSettlementModel.status)
_SETTLEMENT_REVISION = cast(Any, ChatSessionSettlementModel.settled_revision)
_SETTLEMENT_GENERATION = cast(Any, ChatSessionSettlementModel.settlement_generation)
_SETTLEMENT_SELECTION_KIND = cast(Any, ChatSessionSettlementModel.selection_kind)
_SETTLEMENT_SELECTED_MESSAGE_ID = cast(Any, ChatSessionSettlementModel.selected_message_id)


async def initialize_session_settlement(
    db_session: AsyncSession,
    session: ChatSession,
) -> None:
    try:
        await db_session.flush()
    except IntegrityError as error:
        classified_error = classify_integrity_error(error)
        if classified_error is not None:
            raise classified_error from error
        raise
    db_session.add(
        ChatSessionSettlementModel(
            session_id=session.id,
            status=RuntimeHistoryStatus.SETTLED,
            settled_revision=session.revision,
            settlement_generation=1,
            selection_kind=RuntimeSelectionKind.EMPTY,
            selected_message_id=None,
            settled_action_id=None,
        )
    )


async def advance_settled_session_revision(
    db_session: AsyncSession,
    *,
    session_id: SessionId,
    expected_revision: SessionRevision,
    next_revision: SessionRevision,
) -> None:
    """Keep metadata-only session revision bumps aligned with settled runtime history."""
    result = await db_session.execute(
        update(ChatSessionSettlementModel)
        .where(
            _SETTLEMENT_SESSION_ID == session_id,
            _SETTLEMENT_STATUS == RuntimeHistoryStatus.SETTLED,
            _SETTLEMENT_REVISION == expected_revision,
        )
        .values(
            settled_revision=next_revision,
            settled_action_id=None,
            updated_at=func.now(),
        )
    )
    if affected_rows(result) != 1:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "Durable session settlement revision synchronization failed",
        )


async def initialize_session_runtime_selection(
    db_session: AsyncSession,
    *,
    session_id: SessionId,
    selected_message_id: MessageId,
) -> None:
    """Set the initial runtime leaf for messages saved during session creation."""
    result = await db_session.execute(
        update(ChatSessionSettlementModel)
        .where(
            _SETTLEMENT_SESSION_ID == session_id,
            _SETTLEMENT_STATUS == RuntimeHistoryStatus.SETTLED,
            _SETTLEMENT_SELECTION_KIND == RuntimeSelectionKind.EMPTY,
            _SETTLEMENT_SELECTED_MESSAGE_ID.is_(None),
        )
        .values(
            settlement_generation=_SETTLEMENT_GENERATION + 1,
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=selected_message_id,
            settled_action_id=None,
            updated_at=func.now(),
        )
    )
    if affected_rows(result) != 1:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "Initial runtime selection synchronization failed",
        )


async def settle_session_runtime_leaf(
    db_session: AsyncSession,
    *,
    session_id: SessionId,
    expected_revision: SessionRevision,
    next_revision: SessionRevision,
    selected_message_id: MessageId,
) -> None:
    """Advance settled runtime history for a non-durable message graph save."""
    result = await db_session.execute(
        update(ChatSessionSettlementModel)
        .where(
            _SETTLEMENT_SESSION_ID == session_id,
            _SETTLEMENT_STATUS == RuntimeHistoryStatus.SETTLED,
            _SETTLEMENT_REVISION == expected_revision,
        )
        .values(
            settled_revision=next_revision,
            settlement_generation=_SETTLEMENT_GENERATION + 1,
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=selected_message_id,
            settled_action_id=None,
            updated_at=func.now(),
        )
    )
    if affected_rows(result) != 1:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "Runtime selection settlement synchronization failed",
        )


async def settle_session_runtime_graph_mutation(
    db_session: AsyncSession,
    *,
    session_id: SessionId,
    expected_revision: SessionRevision,
    next_revision: SessionRevision,
    selection: SettledGraphSelection,
) -> None:
    """Stage the complete post-mutation selection before graph rows change."""
    result = await db_session.execute(
        update(ChatSessionSettlementModel)
        .where(
            _SETTLEMENT_SESSION_ID == session_id,
            _SETTLEMENT_STATUS == RuntimeHistoryStatus.SETTLED,
            _SETTLEMENT_REVISION == expected_revision,
        )
        .values(
            settled_revision=next_revision,
            settlement_generation=_SETTLEMENT_GENERATION + 1,
            selection_kind=selection.kind,
            selected_message_id=selection.message_id,
            settled_action_id=None,
            updated_at=func.now(),
        )
    )
    if affected_rows(result) != 1:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "Settled graph mutation synchronization failed",
        )
