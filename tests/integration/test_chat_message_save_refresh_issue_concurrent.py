"""Integration coverage for concurrent chat message save conflicts."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot, GenerationResult, TokenUsage
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.chat.save_chat_messages import SaveChatMessagesUseCase, SaveChatMessagesUseCaseRequest
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.unit.stubs.message_factory import make_text_message


@pytest.mark.asyncio
async def test_concurrent_message_saves_use_independent_unit_of_work_sessions(
    integration_database_url: str,
) -> None:
    """Concurrent requests use separate transactions and one revision winner."""
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    def new_use_case() -> SaveChatMessagesUseCase:
        return SaveChatMessagesUseCase(
            unit_of_work=create_runtime_write_uow(sessions),
            storage=FakeMediaStorage(),
            media_settings=MediaSettings(),
        )

    try:
        setup_uow = create_runtime_write_uow(sessions)
        async with setup_uow:
            user = await setup_uow.user.create_user(
                username=f"concurrent_{uuid.uuid4().hex}",
                email=f"concurrent_{uuid.uuid4().hex}@example.com",
                role=UserRole.USER,
            )
            assert user.id is not None
            user_id = user.id
            await setup_uow.commit()

        initial = await new_use_case().execute(
            SaveChatMessagesUseCaseRequest(
                messages=[make_text_message(MessageRole.USER, "Initial message")],
                user_id=user_id,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
                session_title="Concurrent save test",
            )
        )
        session_id = initial.session.id
        expected_revision = initial.session.revision

        async def save_message_batch(batch_number: int):
            assistant = make_text_message(MessageRole.ASSISTANT, f"Concurrent response {batch_number}")
            assistant.generation_request = GenerationRequestSnapshot(model="gpt-4")
            assistant.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=15))
            return await new_use_case().execute(
                SaveChatMessagesUseCaseRequest(
                    messages=[
                        make_text_message(MessageRole.USER, f"Concurrent message {batch_number}"),
                        assistant,
                    ],
                    user_id=user_id,
                    caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
                    session_id=session_id,
                    expected_revision=expected_revision,
                )
            )

        results = await asyncio.gather(
            *(save_message_batch(batch_number) for batch_number in range(5)),
            return_exceptions=True,
        )

        successes = [result for result in results if not isinstance(result, BaseException)]
        errors = [result for result in results if isinstance(result, BaseException)]
        assert len(successes) == 1
        assert len(errors) == 4
        assert all(isinstance(error, AppException) for error in errors)
        assert all(
            error.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
            for error in errors
            if isinstance(error, AppException)
        )

        verify_uow = create_runtime_write_uow(sessions)
        async with verify_uow:
            persisted_session = await verify_uow.chat_session_query.get_session_by_id(session_id)
            persisted_messages = await verify_uow.chat_message_query.list_session_messages(
                session_id,
                offset=0,
                limit=100,
                order="asc",
            )

        assert persisted_session is not None
        assert persisted_session.revision == expected_revision + 1
        assert len(persisted_messages) == 3
    finally:
        await engine.dispose()
