"""Integration tests for runtime selection produced by message saves."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.database.models import User
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.usecase.chat.get_chat_history import GetChatHistoryUseCase, GetChatHistoryUseCaseRequest
from filomesa.usecase.chat.save_chat_messages import SaveChatMessagesUseCase, SaveChatMessagesUseCaseRequest
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.integration.test_get_chat_history_usecase import _make_chat_history_uow
from tests.unit.stubs.message_factory import make_text_message


@pytest.mark.asyncio
async def test_new_session_save_initializes_runtime_selection_for_history_export(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    """New-session message saves expose a settled selected leaf for canonical history."""

    def session_factory() -> AsyncSession:
        return db_session

    user_id = db_user.id
    assert user_id is not None
    save_use_case = SaveChatMessagesUseCase(
        unit_of_work=create_runtime_write_uow(session_factory),
        storage=FakeMediaStorage(),
        media_settings=MediaSettings(),
    )
    user_message = make_text_message(MessageRole.USER, "initial save prompt")
    assistant_message = make_text_message(MessageRole.ASSISTANT, "initial save answer")

    save_response = await save_use_case.execute(
        SaveChatMessagesUseCaseRequest(
            messages=[user_message, assistant_message],
            user_id=user_id,
            caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
            session_id=None,
            session_title="Initial save",
        )
    )

    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    history_use_case = GetChatHistoryUseCase(
        uow=_make_chat_history_uow(db_session, session_repo, message_repo),
    )

    history = await history_use_case.execute(
        GetChatHistoryUseCaseRequest(
            session_id=save_response.session.id,
            user_id=user_id,
        )
    )

    assert [message.text_content for message in history.messages] == ["initial save prompt", "initial save answer"]

    append_use_case = SaveChatMessagesUseCase(
        unit_of_work=create_runtime_write_uow(session_factory),
        storage=FakeMediaStorage(),
        media_settings=MediaSettings(),
    )
    append_message = make_text_message(MessageRole.USER, "follow-up prompt")

    append_response = await append_use_case.execute(
        SaveChatMessagesUseCaseRequest(
            messages=[append_message],
            user_id=user_id,
            caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
            session_id=save_response.session.id,
            session_title=None,
            expected_revision=save_response.session.revision,
        )
    )

    appended_history = await history_use_case.execute(
        GetChatHistoryUseCaseRequest(
            session_id=append_response.session.id,
            user_id=user_id,
        )
    )

    assert [message.text_content for message in appended_history.messages] == [
        "initial save prompt",
        "initial save answer",
        "follow-up prompt",
    ]
