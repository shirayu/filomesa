"""Shared fixtures for Decision series integration tests: literal messages, labels, and a real-database environment."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import SQLModel

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface
from filomesa.domain.value_objects.content_part import DecisionInputPart, DecisionOutputPart
from filomesa.domain.value_objects.content_part_operations import parse_content_part
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.database.durable_runtime_models import ChatSessionSettlementModel, DurableChatActionModel
from filomesa.infrastructure.database.media_models import ChatMessageMediaAssetModel, MediaAssetModel
from filomesa.infrastructure.database.models import User
from filomesa.usecase.chat.delete_chat_message import DeleteChatMessageUseCase, DeleteChatMessageUseCaseRequest
from filomesa.usecase.chat.save_chat_messages import SaveChatMessagesUseCase, SaveChatMessagesUseCaseRequest
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.runtime_write_test_utils import create_runtime_write_uow

DECISION_INPUT_PART: dict[str, Any] = {
    "type": "decision_input",
    "model": "llama/decider",
    "state": "s",
    "questions": {"q": {"type": "noul", "instructions": "Is it?"}},
}
DECISION_OUTPUT_PART: dict[str, Any] = {
    "type": "decision_output",
    "model": "llama/decider",
    "answers": {"q": {"type": "noul", "noul": 0.5}},
    "usage": {"input_tokens": 1, "output_tokens": 0},
}

NAMES = ["in1", "out1", "in2", "out2", "in3", "out3", "in4", "out4"]
IDS = {name: uuid.UUID(int=index) for index, name in enumerate(NAMES, 1)}
NAME_BY_TOKENS = dict(enumerate(NAMES, 1))


def decision_message(name: str, role: MessageRole, part: dict[str, Any], parent: str | None = None) -> ChatMessage:
    return ChatMessage(
        id=IDS[name],
        role=role,
        parts=[parse_content_part(part)],
        parent_chat_message_id=IDS[parent] if parent else None,
    )


def input_message(name: str, parent: str | None = None) -> ChatMessage:
    """A Decision input labelled by its state, so portable readbacks can map re-keyed messages back to a name."""
    return decision_message(name, MessageRole.USER, {**DECISION_INPUT_PART, "state": name}, parent)


def output_message(name: str, parent: str) -> ChatMessage:
    """A Decision result labelled by its output token count, which indexes `NAMES`."""
    usage = {"input_tokens": 1, "output_tokens": list(IDS).index(name) + 1}
    return decision_message(name, MessageRole.ASSISTANT, {**DECISION_OUTPUT_PART, "usage": usage}, parent)


def label_of(message: ChatMessage) -> str:
    part = message.parts[0]
    if isinstance(part, DecisionInputPart):
        return part.state
    assert isinstance(part, DecisionOutputPart)
    return NAME_BY_TOKENS[part.usage.output_tokens]


def edges_by_label(messages: list[ChatMessage]) -> dict[str, str | None]:
    """Parent relations by label, independent of the message IDs a store or importer assigned."""
    labels_by_message: dict[MessageId | None, str] = {message.id: label_of(message) for message in messages}
    return {
        label_of(message): None
        if message.parent_chat_message_id is None
        else labels_by_message[message.parent_chat_message_id]
        for message in messages
    }


class NoImages(ImageTransformerInterface):
    async def transform(self, raw_data: bytes) -> tuple[()]:
        return ()

    def close(self) -> None:
        return None


class Env:
    def __init__(self, db_session: AsyncSession, user: User) -> None:
        self.db_session = db_session
        self.uow: UnitOfWorkInterface = create_runtime_write_uow(lambda: db_session)
        self.storage = FakeMediaStorage()
        assert user.id is not None
        self.user_id = user.id
        self.save_case = SaveChatMessagesUseCase(self.uow, self.storage, MediaSettings())

    async def save(
        self,
        messages: list[ChatMessage],
        session_id: SessionId | None = None,
        revision: SessionRevision | None = None,
    ) -> Any:
        return await self.save_case.execute(
            SaveChatMessagesUseCaseRequest(
                messages=messages,
                user_id=self.user_id,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
                session_id=session_id,
                session_title=None if session_id else "Decision",
                expected_revision=revision,
            )
        )

    async def graph(self, session_id: SessionId) -> dict[uuid.UUID, uuid.UUID | None]:
        async with self.uow:
            messages = await self.uow.chat_message_list.list_session_messages(session_id, 0, None, "asc")
        return {message.id: message.parent_chat_message_id for message in messages if message.id}

    async def edges(self, session_id: SessionId) -> dict[str, str | None]:
        async with self.uow:
            return edges_by_label(await self.uow.chat_message_list.list_session_messages(session_id, 0, None, "asc"))

    async def owned_state(self) -> list[list[dict[str, Any]]]:
        """Runtime action rows, settled selection, and media records and links, which a rejection must not touch."""
        models: list[type[SQLModel]] = [
            DurableChatActionModel,
            ChatSessionSettlementModel,
            MediaAssetModel,
            ChatMessageMediaAssetModel,
        ]
        state: list[list[dict[str, Any]]] = []
        for model in models:
            rows = (await self.db_session.execute(select(model))).scalars().all()
            state.append(sorted((row.model_dump(mode="json") for row in rows), key=repr))
        return state

    async def revision(self, session_id: SessionId) -> SessionRevision:
        async with self.uow:
            session = await self.uow.chat_session_query.get_session_by_id(session_id)
        assert session is not None
        return session.revision

    async def delete(self, session_id: SessionId, name: str) -> None:
        await DeleteChatMessageUseCase(self.uow, self.storage).execute(
            DeleteChatMessageUseCaseRequest(
                session_id=session_id,
                message_id=IDS[name],
                user_id=self.user_id,
                expected_revision=await self.revision(session_id),
            )
        )
