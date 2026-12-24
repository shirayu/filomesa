"""Integration test for ChatMessage JSON serialization with real database."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ExternalApiErrorCode
from filomesa.domain.value_objects.chat_session import ChatSession as DomainChatSession
from filomesa.domain.value_objects.chat_session import ChatSessionMetadata
from filomesa.domain.value_objects.generation_record import (
    GenerationContextSelection,
    GenerationFailure,
    GenerationFailureSource,
    GenerationRequestSnapshot,
    GenerationResult,
    StreamFailurePhase,
    TokenUsage,
)
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.infrastructure.database.models import User
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.unit.stubs.message_factory import make_text_message


@pytest.mark.asyncio
async def test_chat_message_generation_json_serialization_with_real_db(db_session: AsyncSession, db_user: User) -> None:
    """Test that generation_request/result fields are properly serialized to JSON in real database."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    domain_session = DomainChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=ChatSessionMetadata(message_count=0, models_used=None),
    )
    await session_repo.create_session(domain_session)

    message_id = uuid.uuid4()
    domain_message = make_text_message(
        DomainMessageRole.ASSISTANT,
        "Hello, world!",
        message_id=message_id,
        session_id=session_id,
        user_id=user_id,
    )
    domain_message.created_at = datetime.now(UTC)
    expected_options = ProviderRequestOptions.model_validate(
        {"chat_template_kwargs": {"template": "x" * 2048, "rows": [{"name": "a" * 512}, {"name": "b"}]}}
    )
    domain_message.generation_request = GenerationRequestSnapshot(
        model="gpt-4",
        provider_request_options=expected_options,
        context_selection=GenerationContextSelection(
            message_ids=[
                uuid.UUID("00000000-0000-0000-0000-000000000001"),
                uuid.UUID("00000000-0000-0000-0000-000000000002"),
            ],
        ),
    )
    domain_message.generation_result = GenerationResult(
        token_usage=TokenUsage(total_tokens=100),
        failure=GenerationFailure(
            source=GenerationFailureSource.SERVER_OBSERVED,
            error_id=uuid.UUID("0191d3a4-0000-7000-8000-000000000001"),
            error_code=ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED,
            phase=StreamFailurePhase.PROVIDER_LOAD_EOF,
        ),
    )

    saved_message = await message_repo.add_session_message(session_id, domain_message)

    assert saved_message.id == message_id
    assert saved_message.generation_request is not None
    assert saved_message.generation_request.model == "gpt-4"
    assert saved_message.generation_result is not None
    assert saved_message.generation_result.token_usage is not None
    assert saved_message.generation_result.token_usage.total_tokens == 100

    retrieved_message = await message_repo.get_message_by_id(message_id)
    assert retrieved_message is not None
    assert retrieved_message.id == message_id
    assert retrieved_message.generation_request is not None
    assert isinstance(retrieved_message.generation_request, GenerationRequestSnapshot)
    assert retrieved_message.generation_request.model == "gpt-4"
    assert retrieved_message.generation_request.provider_request_options == expected_options
    assert retrieved_message.generation_request.context_selection is not None
    assert retrieved_message.generation_request.context_selection.message_ids == [
        uuid.UUID("00000000-0000-0000-0000-000000000001"),
        uuid.UUID("00000000-0000-0000-0000-000000000002"),
    ]
    assert retrieved_message.generation_result is not None
    assert retrieved_message.generation_result.failure is not None
    assert retrieved_message.generation_result.failure.model_dump(mode="json") == {
        "source": "server_observed",
        "error_id": "0191d3a4-0000-7000-8000-000000000001",
        "error_code": "error.externalApi.openaiStreamInterrupted",
        "phase": "provider_load_eof",
    }
    assert retrieved_message.generation_result.token_usage is not None
    assert retrieved_message.generation_result.token_usage.total_tokens == 100


@pytest.mark.asyncio
async def test_chat_session_metadata_json_serialization_with_real_db(db_session: AsyncSession, db_user: User) -> None:
    """Test that ChatSessionMetadata is properly serialized to JSON in real database."""
    session_repo = ChatSessionRepositoryImpl(db_session)

    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    domain_session = DomainChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=ChatSessionMetadata(message_count=5, models_used=["gpt-4", "gpt-3.5-turbo"]),
    )
    saved_session = await session_repo.create_session(domain_session)

    assert saved_session.id == session_id
    assert saved_session.metadata is not None
    assert saved_session.metadata.message_count == 5
    assert saved_session.metadata.models_used == ["gpt-4", "gpt-3.5-turbo"]

    retrieved_session = await session_repo.get_session_by_id(session_id)
    assert retrieved_session is not None
    assert retrieved_session.id == session_id
    assert retrieved_session.metadata is not None
    assert isinstance(retrieved_session.metadata, ChatSessionMetadata)
    assert retrieved_session.metadata.message_count == 5
    assert retrieved_session.metadata.models_used == ["gpt-4", "gpt-3.5-turbo"]


@pytest.mark.asyncio
async def test_update_session_with_metadata(db_session: AsyncSession, db_user: User) -> None:
    """Test updating a session with new metadata."""
    session_repo = ChatSessionRepositoryImpl(db_session)

    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    domain_session = DomainChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=ChatSessionMetadata(message_count=0, models_used=None),
    )
    await session_repo.create_session(domain_session)

    domain_session.metadata = ChatSessionMetadata(message_count=10, models_used=["gpt-4"])
    updated_session = await session_repo.update_session(domain_session)

    assert updated_session.metadata is not None
    assert updated_session.metadata.message_count == 10
    assert updated_session.metadata.models_used == ["gpt-4"]

    retrieved_session = await session_repo.get_session_by_id(session_id)
    assert retrieved_session is not None
    assert retrieved_session.metadata is not None
    assert retrieved_session.metadata.message_count == 10
    assert retrieved_session.metadata.models_used == ["gpt-4"]
