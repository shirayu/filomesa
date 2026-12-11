"""Revision-boundary tests for SaveChatMessagesUseCase."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.save_chat_messages import SaveChatMessagesUseCase, SaveChatMessagesUseCaseRequest
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationStepKind,
    PersistedSessionCreateIntent,
)
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
async def test_import_create_returns_import_policy_evidence() -> None:
    use_case = SaveChatMessagesUseCase(
        unit_of_work=StubUnitOfWork(),
        storage=AsyncMock(spec=MediaStorageInterface),
        media_settings=MediaSettings(),
    )

    response = await use_case.execute(
        SaveChatMessagesUseCaseRequest(
            messages=[make_text_message(MessageRole.USER, "Imported message")],
            user_id=uuid.uuid4(),
            caller_kind=PersistedMutationCallerKind.CHAT_SESSION_IMPORT_API,
            create_intent=PersistedSessionCreateIntent.IMPORT,
        )
    )

    assert response.evidence.mutation_id == PersistedMutationId.IMPORT_SESSION
    assert response.evidence.caller_kind == PersistedMutationCallerKind.CHAT_SESSION_IMPORT_API
    assert response.evidence.persisted_step_kind == PersistedMutationStepKind.SESSION_IMPORT_CREATE


@pytest.mark.asyncio
async def test_import_create_rejects_session_save_adapter_caller_before_creation() -> None:
    """Create intent and adapter provenance must select the same catalog entry."""
    uow = StubUnitOfWork()
    use_case = SaveChatMessagesUseCase(
        unit_of_work=uow,
        storage=AsyncMock(spec=MediaStorageInterface),
        media_settings=MediaSettings(),
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(
            SaveChatMessagesUseCaseRequest(
                messages=[make_text_message(MessageRole.USER, "Imported message")],
                user_id=uuid.uuid4(),
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
                create_intent=PersistedSessionCreateIntent.IMPORT,
            )
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert "import_session is not allowed for chat_session_save_api" in str(exc_info.value)
    uow._chat_session_command.create_session_calls.assert_not_called()
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_save_new_session_rejects_reusing_existing_message_id() -> None:
    """The create path must not treat an existing message as a retry for a new session."""
    uow = StubUnitOfWork()
    use_case = SaveChatMessagesUseCase(
        unit_of_work=uow,
        storage=AsyncMock(spec=MediaStorageInterface),
        media_settings=MediaSettings(),
    )
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    existing_session = await uow.chat_session_command.create_session(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="Existing",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
        )
    )
    existing_message = make_text_message(
        MessageRole.USER,
        "already saved",
        message_id=uuid.uuid4(),
        session_id=existing_session.id,
        user_id=user_id,
    )
    await uow.chat_message_command.add_session_message(existing_session.id, existing_message)

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(
            SaveChatMessagesUseCaseRequest(
                messages=[existing_message.model_copy(update={"session_id": None})],
                user_id=user_id,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
                session_id=None,
                session_title="New",
            )
        )

    assert exc_info.value.error_code == ChatErrorCode.MESSAGE_NOT_FOUND
    uow.assert_not_committed()
