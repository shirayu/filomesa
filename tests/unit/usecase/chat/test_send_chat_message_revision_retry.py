"""Regression tests for send-message revision retry behavior."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.conftest import make_session as _make_session


@pytest.mark.asyncio
async def test_send_chat_message_retry_reuses_existing_user_message_revision_baton() -> None:
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()

    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"retry ok"},"finish_reason":"stop"}]}\n\n')
        yield event_from_sse_fixture("data: [DONE]\n\n")

    provider.stream_chat_from_messages.side_effect = sse_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.resolve_async.return_value = provider

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    user_message = ChatMessage(
        id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="D")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    session = await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, user_message)
    await uow.chat_session_command.update_session(session.model_copy(update={"revision": 2}))

    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            message=user_message,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    _ = [chunk async for chunk in response.completion]

    saved_session = await uow.chat_session_query.get_session_by_id(session_id)
    assert saved_session is not None
    assert saved_session.revision == 3


@pytest.mark.asyncio
async def test_send_chat_message_rejects_reused_user_message_id_with_different_content() -> None:
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()
    registry = MagicMock(spec=ProviderRegistryInterface)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    existing_message = ChatMessage(
        id=message_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="original")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    retry_message = existing_message.model_copy(update={"parts": [TextPart(type=ContentPartType.TEXT, text="changed")]})
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, existing_message)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            SendChatMessageUseCaseRequest(
                session_id=session_id,
                message=retry_message,
                user_id=user_id,
                expected_revision=1,
                model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
                params=ChatParams(),
                assistant_message_id=uuid.uuid4(),
                chat_prompt_config=None,
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_send_chat_message_retry_rejects_existing_user_message_after_later_revision() -> None:
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.resolve_async.return_value = MagicMock(spec=LLMProviderInterface)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    user_message = ChatMessage(
        id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="D")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    session = await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, user_message)
    await uow.chat_session_command.update_session(session.model_copy(update={"revision": 3}))

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            SendChatMessageUseCaseRequest(
                session_id=session_id,
                message=user_message,
                user_id=user_id,
                expected_revision=1,
                model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
                params=ChatParams(),
                assistant_message_id=uuid.uuid4(),
                chat_prompt_config=None,
            )
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT


def test_chat_usecases_do_not_predict_next_revision_from_expected_revision() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    checked_paths = [
        repo_root / "filomesa" / "usecase" / "chat",
        repo_root / "filomesa" / "usecase" / "common",
    ]
    forbidden = ("expected_revision + 1", "request.expected_revision + 1")
    offenders: list[str] = []

    for checked_path in checked_paths:
        for path in checked_path.rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            if any(pattern in text for pattern in forbidden):
                offenders.append(str(path.relative_to(repo_root)))

    assert offenders == []


def test_chat_usecases_do_not_use_payload_identity_as_direct_success_condition() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    checked_path = repo_root / "filomesa" / "usecase" / "chat"
    offenders: list[str] = []

    for path in checked_path.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "is_same_persisted_message_payload" in text:
            offenders.append(str(path.relative_to(repo_root)))

    assert offenders == []
