"""Tests for active-path and unbounded chat history export."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.durable_action_state import SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeHistoryStatus, RuntimeSelectionKind
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.get_chat_history import (
    GetChatHistoryUseCase,
    GetChatHistoryUseCaseRequest,
    _collect_active_path_identities,
    _select_active_path_messages,
)
from tests.factories import make_settlement_generation
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _settle_for_export(uow: StubUnitOfWork, session: ChatSession, selected_message_id: uuid.UUID | None) -> None:
    selection_kind = (
        RuntimeSelectionKind.SELECTED_LEAF if selected_message_id is not None else RuntimeSelectionKind.EMPTY
    )
    uow.durable_action.settlements[session.id] = SessionSettlementRecord(
        session_id=session.id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=session.revision,
        settlement_generation=make_settlement_generation(2),
        selection_kind=selection_kind,
        selected_message_id=selected_message_id,
        settled_action_id=None,
        updated_at=datetime.now(UTC),
    )


class TestGetChatHistoryActivePath:
    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        return StubUnitOfWork()

    @pytest.fixture
    def use_case(self, uow: StubUnitOfWork) -> GetChatHistoryUseCase:
        return GetChatHistoryUseCase(uow=uow)

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        return uuid.uuid4()

    @pytest.fixture
    def sample_session(self, user_id: uuid.UUID) -> ChatSession:
        session_id = uuid.uuid4()
        now = datetime.now(UTC)
        return ChatSession(
            id=session_id,
            user_id=user_id,
            title="Test Session",
            created_at=now,
            last_activity=now,
        )

    async def _add_tree(
        self,
        uow: StubUnitOfWork,
        session: ChatSession,
        user_id: uuid.UUID,
    ) -> tuple[ChatMessage, ChatMessage, ChatMessage, ChatMessage]:
        root = make_text_message(MessageRole.USER, "root", session_id=session.id, user_id=user_id)
        branch = make_text_message(MessageRole.ASSISTANT, "branch", session_id=session.id, user_id=user_id)
        sibling = make_text_message(MessageRole.ASSISTANT, "sibling", session_id=session.id, user_id=user_id)
        leaf = make_text_message(MessageRole.USER, "leaf", session_id=session.id, user_id=user_id)
        branch.parent_chat_message_id = root.id
        sibling.parent_chat_message_id = root.id
        leaf.parent_chat_message_id = branch.id
        for message in (root, branch, sibling, leaf):
            await uow.chat_message_command.add_session_message(session.id, message)
        return root, branch, sibling, leaf

    @pytest.mark.asyncio
    async def test_active_message_id_restricts_to_root_to_leaf_path(
        self,
        use_case: GetChatHistoryUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        await uow.chat_session_command.create_session(sample_session)
        root, branch, sibling, leaf = await self._add_tree(uow, sample_session, user_id)
        _settle_for_export(uow, sample_session, leaf.id)

        result = await use_case.execute(
            GetChatHistoryUseCaseRequest(
                session_id=sample_session.id,
                user_id=user_id,
                active_message_id=leaf.id,
            )
        )

        assert [message.id for message in result.messages] == [root.id, branch.id, leaf.id]
        assert sibling.id not in [message.id for message in result.messages]

    @pytest.mark.asyncio
    async def test_active_message_id_rejects_non_leaf_message(
        self,
        use_case: GetChatHistoryUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        await uow.chat_session_command.create_session(sample_session)
        root, _, _, leaf = await self._add_tree(uow, sample_session, user_id)
        _settle_for_export(uow, sample_session, leaf.id)

        with pytest.raises(AppException, match="not a leaf"):
            await use_case.execute(
                GetChatHistoryUseCaseRequest(
                    session_id=sample_session.id,
                    user_id=user_id,
                    active_message_id=root.id,
                )
            )

    @pytest.mark.asyncio
    async def test_none_limit_returns_all_messages_for_unbounded_export(
        self,
        use_case: GetChatHistoryUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        await uow.chat_session_command.create_session(sample_session)
        messages = [
            make_text_message(
                MessageRole.USER,
                f"message-{index}",
                session_id=sample_session.id,
                user_id=user_id,
            )
            for index in range(101)
        ]
        for message in messages:
            await uow.chat_message_command.add_session_message(sample_session.id, message)
        _settle_for_export(uow, sample_session, messages[-1].id)

        result = await use_case.execute(
            GetChatHistoryUseCaseRequest(session_id=sample_session.id, user_id=user_id, limit=None)
        )

        assert [message.id for message in result.messages] == [message.id for message in messages]


def test_active_path_rejects_missing_active_message_and_broken_parent_chain() -> None:
    root = make_text_message(MessageRole.USER, "root")
    with pytest.raises(AppException, match="was not found"):
        _select_active_path_messages([root], uuid.uuid4())

    child = make_text_message(MessageRole.ASSISTANT, "child")
    child.parent_chat_message_id = uuid.uuid4()
    assert child.id is not None
    with pytest.raises(AppException, match="Broken parent chain"):
        _select_active_path_messages([child], child.id)


def test_active_path_rejects_missing_id_and_circular_parent_chain() -> None:
    no_id = make_text_message(MessageRole.USER, "no id")
    no_id.id = None
    with pytest.raises(AppException, match="has no ID"):
        _collect_active_path_identities({}, no_id)

    first = make_text_message(MessageRole.USER, "first")
    second = make_text_message(MessageRole.ASSISTANT, "second")
    assert first.id is not None
    assert second.id is not None
    first.parent_chat_message_id = second.id
    second.parent_chat_message_id = first.id
    with pytest.raises(AppException, match="Cyclic parent chain"):
        _collect_active_path_identities({first.id: first, second.id: second}, first)
