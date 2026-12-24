"""Real-database environment for provider failures on the durable send and continuation streams."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator, Callable
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from filomesa.domain.errors.codes import ExternalApiErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.background_task_supervisor import BackgroundTaskSupervisorInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionMetadata
from filomesa.domain.value_objects.chat_stream_event import (
    ChatStreamEvent,
    DoneEvent,
    ProviderChunkEvent,
    StreamChoice,
    StreamDelta,
    StreamErrorEvent,
)
from filomesa.domain.value_objects.durable_action_contract import ContinueActionTarget, SendActionTarget
from filomesa.domain.value_objects.durable_action_target import edited_content_digest
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.streaming_error import StreamingErrorType
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.providers.streaming_error_serializer import format_stream_error
from filomesa.infrastructure.services.chat_stream_registry_impl import InProcessChatStreamRegistry
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCase
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.integration.conftest import build_test_message
from tests.integration.runtime_write_test_utils import create_runtime_write_uow

MODEL = "failing-provider/model"
ProviderStream = Callable[..., AsyncGenerator[ChatStreamEvent]]


def text_chunk(content: str) -> ProviderChunkEvent:
    return ProviderChunkEvent(choices=[StreamChoice(delta=StreamDelta(content=content))])


def load_failure() -> StreamErrorEvent:
    """The frame the adapter emits when a provider closes the stream while it is loading a model."""
    return format_stream_error(
        AppException(
            ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED,
            "Provider stream ended before completion.",
            context={"phase": "provider_load_eof", "chunk_count": 0},
        ),
        StreamingErrorType.API_ERROR,
    )


def replay(*events: ChatStreamEvent) -> ProviderStream:
    async def stream(*_args: object, **_kwargs: object) -> AsyncGenerator[ChatStreamEvent]:
        for event in events:
            yield event

    return stream


class FailureEnv:
    """One user and session, with the stored state read back through plain SQL."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self.sessions = sessions
        self.user_id: UserId = uuid.uuid4()
        self.session_id: SessionId = uuid.uuid4()
        self.assistant_id: MessageId = uuid.uuid4()
        self.question_id: MessageId = uuid.uuid4()
        self.source_id: MessageId = uuid.uuid4()
        self.registry = InProcessChatStreamRegistry()
        self.provider = MagicMock(spec=LLMProviderInterface)
        self.provider_registry = MagicMock()
        self.provider_registry.resolve_identifier_async = AsyncMock(return_value=None)
        self.provider_registry.resolve_async = AsyncMock(return_value=self.provider)

    async def seed(self, *, source_text: str | None = None) -> None:
        """Create the session; with ``source_text`` also a question and an answer selected for continuation."""
        uow = create_runtime_write_uow(self.sessions)
        async with uow:
            name = f"provider_failure_{uuid.uuid4().hex[:12]}"
            user = await uow.user.create_user(username=name, email=f"{name}@example.com", role=UserRole.USER)
            assert user.id is not None
            self.user_id = user.id
            now = await uow.durable_action.get_db_now()
            await uow.chat_session_command.create_session(
                ChatSession(
                    id=self.session_id,
                    user_id=self.user_id,
                    title="provider failure",
                    created_at=now,
                    last_activity=now,
                    metadata=ChatSessionMetadata(message_count=0, models_used=None),
                )
            )
            if source_text is not None:
                for message_id, role, content, parent_id in (
                    (self.question_id, MessageRole.USER, "question", None),
                    (self.source_id, MessageRole.ASSISTANT, source_text, self.question_id),
                ):
                    message = build_test_message(
                        message_id, self.session_id, self.user_id, role=role, content=content, created_at=now
                    )
                    message.parent_chat_message_id = parent_id
                    await uow.chat_message_command.add_session_message(self.session_id, message)
                await uow.chat_session_command.initialize_session_runtime_selection(self.session_id, self.source_id)
            await uow.commit()

    async def send(
        self,
        stream: ProviderStream,
        *,
        content: str = "question",
        parent_id: MessageId | None = None,
        revision: SessionRevision = 1,
        supervisor: BackgroundTaskSupervisorInterface | None = None,
    ) -> AsyncGenerator[ChatStreamEvent]:
        self.provider.stream_chat_from_messages.side_effect = stream
        self.assistant_id = uuid.uuid4()
        question_id: MessageId = uuid.uuid4()
        self.question_id = question_id
        message = build_test_message(
            question_id,
            self.session_id,
            self.user_id,
            role=MessageRole.USER,
            content=content,
            created_at=datetime.now(UTC),
        )
        message.parent_chat_message_id = parent_id
        response = await SendChatMessageUseCase(
            uow=create_runtime_write_uow(self.sessions),
            storage=MagicMock(),
            provider_registry=self.provider_registry,
            media_settings=MediaSettings(),
            abort_persist_timeout_seconds=5,
            stream_registry=self.registry,
            uow_factory=lambda: create_runtime_write_uow(self.sessions),
            background_task_supervisor=supervisor,
        ).execute(
            SendChatMessageUseCaseRequest(
                session_id=self.session_id,
                user_id=self.user_id,
                message=message,
                expected_revision=revision,
                action_id=uuid.uuid4(),
                request_correlation_id=uuid.uuid4(),
                target=SendActionTarget(
                    action_kind=DurableActionKind.SEND,
                    user_message_id=question_id,
                    parent_message_id=parent_id,
                    assistant_message_id=self.assistant_id,
                ),
                action_kind=DurableActionKind.SEND,
                assistant_message_id=self.assistant_id,
                model_identifier=ModelIdentifier.parse(MODEL),
                params=ChatParams(temperature=0.25),
                chat_prompt_config=None,
            )
        )
        return response.completion

    async def continue_source(
        self, stream: ProviderStream, *, delete_source: bool = False, edited_content: str | None = None
    ) -> AsyncGenerator[ChatStreamEvent]:
        self.provider.stream_chat_from_messages.side_effect = stream
        self.assistant_id = uuid.uuid4()
        response = await ContinueAssistantMessageUseCase(
            uow=create_runtime_write_uow(self.sessions),
            storage=MagicMock(),
            provider_registry=self.provider_registry,
            media_settings=MediaSettings(),
            abort_persist_timeout_seconds=5,
            stream_registry=self.registry,
            uow_factory=lambda: create_runtime_write_uow(self.sessions),
        ).execute(
            ContinueAssistantMessageUseCaseRequest(
                session_id=self.session_id,
                source_message_id=self.source_id,
                assistant_message_id=self.assistant_id,
                user_id=self.user_id,
                edited_content=edited_content,
                delete_source_after_continue=delete_source,
                expected_revision=1,
                model_identifier=ModelIdentifier.parse(MODEL),
                params=ChatParams(temperature=0.25),
                chat_prompt_config=None,
                action_id=uuid.uuid4(),
                request_correlation_id=uuid.uuid4(),
                target=ContinueActionTarget(
                    action_kind=DurableActionKind.CONTINUE,
                    source_assistant_message_id=self.source_id,
                    parent_message_id=self.question_id,
                    assistant_message_id=self.assistant_id,
                    delete_source=delete_source,
                    edited_content_digest=edited_content_digest(edited_content),
                ),
            )
        )
        return response.completion

    async def reassign_fence(self) -> None:
        """Move the open action to a newer fence, as a competing owner would."""
        session = self.sessions()
        uow = create_runtime_write_uow(lambda: session)
        async with uow:
            await session.execute(
                text("UPDATE durable_chat_actions SET fence = fence + 1 WHERE session_id = :id"),
                {"id": self.session_id},
            )
            await uow.commit()

    async def messages(self) -> dict[MessageId, dict[str, Any]]:
        async with self.sessions() as session:
            rows = await session.execute(
                text(
                    "SELECT id, role::text, text_content, parent_chat_message_id AS parent, generation_request, "
                    "generation_result, continuation_source_message_id AS source, "
                    "deleted_source_message_id AS deleted_source, deleted_source_replay_snapshot AS snapshot "
                    "FROM chat_messages WHERE session_id = :id"
                ),
                {"id": self.session_id},
            )
            return {row["id"]: dict(row) for row in rows.mappings()}

    async def settlement(self) -> tuple[int, str, MessageId | None, str, dict[str, Any] | None]:
        """Session revision, history status, selected leaf, and the latest action's state and result."""
        async with self.sessions() as session:
            row = (
                await session.execute(
                    text(
                        "SELECT s.revision, h.status, h.selected_message_id, a.state, a.terminal_result "
                        "FROM chat_sessions s JOIN chat_session_settlements h ON h.session_id = s.id "
                        "JOIN durable_chat_actions a ON a.session_id = s.id "
                        "WHERE s.id = :id ORDER BY a.created_at DESC LIMIT 1"
                    ),
                    {"id": self.session_id},
                )
            ).one()
            return (row[0], row[1], row[2], row[3], row[4])


def frame_kinds(events: list[ChatStreamEvent]) -> list[str]:
    return [str(event.kind) for event in events]


DONE = DoneEvent()
