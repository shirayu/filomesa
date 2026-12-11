"""Tests for DeleteChatMessagesUseCase (batch/branch delete)."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.delete_chat_messages import (
    DeleteChatMessagesUseCase,
    DeleteChatMessagesUseCaseRequest,
    DeleteChatMessagesUseCaseResponse,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationStepKind,
)
from tests.unit.stubs.chat_message_repositories import StubChatMessageQueryRepository
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestDeleteChatMessagesUseCase:
    """Test cases for DeleteChatMessagesUseCase."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Create stub unit of work."""
        return StubUnitOfWork(initialize_session_settlements=True)

    @pytest.fixture
    def use_case(self, uow: StubUnitOfWork) -> DeleteChatMessagesUseCase:
        """Create DeleteChatMessagesUseCase instance."""
        return DeleteChatMessagesUseCase(uow=uow)

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.uuid4()

    @pytest.fixture
    def session_id(self) -> uuid.UUID:
        """Sample session ID."""
        return uuid.uuid4()

    @pytest.fixture
    def parent_id(self) -> uuid.UUID:
        """Sample parent message ID shared by the sibling branch set."""
        return uuid.uuid4()

    def _make_sibling(
        self,
        *,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        parent_id: uuid.UUID | None,
        content: str,
    ) -> ChatMessage:
        message_id = uuid.uuid4()
        msg = make_text_message(
            MessageRole.ASSISTANT, content, message_id=message_id, session_id=session_id, user_id=user_id
        )
        msg.parent_chat_message_id = parent_id
        msg.created_at = datetime.now(UTC)
        return msg

    @pytest.mark.asyncio
    async def test_delete_chat_messages_success_removes_all_siblings_and_descendants(
        self,
        use_case: DeleteChatMessagesUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        parent_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """A batch delete removes every requested sibling and its descendants in one mutation."""
        await uow.chat_session_command.create_session(sample_session)

        parent = self._make_sibling(session_id=session_id, user_id=user_id, parent_id=None, content="Parent")
        parent.id = parent_id
        sibling_a = self._make_sibling(session_id=session_id, user_id=user_id, parent_id=parent_id, content="A")
        sibling_b = self._make_sibling(session_id=session_id, user_id=user_id, parent_id=parent_id, content="B")
        await uow.chat_message_command.add_session_message(session_id, parent)
        await uow.chat_message_command.add_session_message(session_id, sibling_a)
        await uow.chat_message_command.add_session_message(session_id, sibling_b)

        # sibling_a has one descendant; sibling_b has none.
        descendant_of_a = self._make_sibling(
            session_id=session_id, user_id=user_id, parent_id=sibling_a.id, content="A-child"
        )
        non_sibling = self._make_sibling(
            session_id=session_id,
            user_id=user_id,
            parent_id=None,
            content="Different parent",
        )
        await uow.chat_message_command.add_session_message(session_id, descendant_of_a)
        await uow.chat_message_command.add_session_message(session_id, non_sibling)

        assert sibling_a.id is not None
        assert sibling_b.id is not None
        request = DeleteChatMessagesUseCaseRequest(
            session_id=session_id,
            target_message_id=sibling_a.id,
            user_id=user_id,
            expected_revision=1,
        )

        result: DeleteChatMessagesUseCaseResponse = await use_case.execute(request)

        assert isinstance(result, DeleteChatMessagesUseCaseResponse)
        assert set(result.deleted_message_ids) == {sibling_a.id, sibling_b.id}
        assert result.deleted_descendant_count == 1
        assert result.evidence.mutation_id == PersistedMutationId.BRANCH_DELETE
        assert result.evidence.caller_kind == PersistedMutationCallerKind.CHAT_BRANCH_DELETE_API
        assert result.evidence.persisted_step_kind == PersistedMutationStepKind.BRANCH_DELETE
        assert result.evidence.session_revision == 2
        assert uow._committed is True
        assert uow.media_asset_cleanup.marked_unreferenced_keys == [()]

        # No partial mutation: every requested id and its descendant are gone.
        assert await uow.chat_message_by_id_query.get_message_by_id(sibling_a.id) is None
        assert await uow.chat_message_by_id_query.get_message_by_id(sibling_b.id) is None
        assert descendant_of_a.id is not None
        assert await uow.chat_message_by_id_query.get_message_by_id(descendant_of_a.id) is None
        assert non_sibling.id is not None
        assert await uow.chat_message_by_id_query.get_message_by_id(non_sibling.id) is not None

    @pytest.mark.asyncio
    async def test_delete_chat_messages_targeting_top_level_deletes_all_canonical_roots(
        self,
        use_case: DeleteChatMessagesUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """A root target selects every top-level sibling from canonical state."""
        await uow.chat_session_command.create_session(sample_session)
        root_a = self._make_sibling(session_id=session_id, user_id=user_id, parent_id=None, content="Root A")
        root_b = self._make_sibling(session_id=session_id, user_id=user_id, parent_id=None, content="Root B")
        child = self._make_sibling(session_id=session_id, user_id=user_id, parent_id=root_a.id, content="Child")
        await uow.chat_message_command.add_session_message(session_id, root_a)
        await uow.chat_message_command.add_session_message(session_id, root_b)
        await uow.chat_message_command.add_session_message(session_id, child)

        assert root_a.id is not None
        assert root_b.id is not None
        assert child.id is not None
        result = await use_case.execute(
            DeleteChatMessagesUseCaseRequest(
                session_id=session_id,
                target_message_id=root_a.id,
                user_id=user_id,
                expected_revision=1,
            )
        )

        assert set(result.deleted_message_ids) == {root_a.id, root_b.id}
        assert result.deleted_descendant_count == 1
        assert await uow.chat_message_by_id_query.get_message_by_id(root_a.id) is None
        assert await uow.chat_message_by_id_query.get_message_by_id(root_b.id) is None
        assert await uow.chat_message_by_id_query.get_message_by_id(child.id) is None

    @pytest.mark.asyncio
    async def test_delete_chat_messages_stale_revision_conflict_leaves_no_partial_delete(
        self,
        use_case: DeleteChatMessagesUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        parent_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """A stale expected_revision conflicts and does not delete any requested sibling."""
        await uow.chat_session_command.create_session(sample_session)
        sibling_a = self._make_sibling(session_id=session_id, user_id=user_id, parent_id=parent_id, content="A")
        sibling_b = self._make_sibling(session_id=session_id, user_id=user_id, parent_id=parent_id, content="B")
        await uow.chat_message_command.add_session_message(session_id, sibling_a)
        await uow.chat_message_command.add_session_message(session_id, sibling_b)

        assert sibling_a.id is not None
        assert sibling_b.id is not None
        request = DeleteChatMessagesUseCaseRequest(
            session_id=session_id,
            target_message_id=sibling_a.id,
            user_id=user_id,
            expected_revision=99,
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
        assert uow._committed is False
        # Neither sibling was removed: the mutation is all-or-nothing.
        assert await uow.chat_message_by_id_query.get_message_by_id(sibling_a.id) is not None
        assert await uow.chat_message_by_id_query.get_message_by_id(sibling_b.id) is not None

    @pytest.mark.asyncio
    async def test_delete_chat_messages_missing_target_raises_and_deletes_nothing(
        self,
        use_case: DeleteChatMessagesUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        parent_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """A missing target does not delete a sibling discovered from canonical state."""
        await uow.chat_session_command.create_session(sample_session)
        sibling_a = self._make_sibling(session_id=session_id, user_id=user_id, parent_id=parent_id, content="A")
        await uow.chat_message_command.add_session_message(session_id, sibling_a)

        missing_id = uuid.uuid4()
        assert sibling_a.id is not None
        request = DeleteChatMessagesUseCaseRequest(
            session_id=session_id,
            target_message_id=missing_id,
            user_id=user_id,
            expected_revision=1,
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.MESSAGE_NOT_FOUND
        assert uow._committed is False
        # sibling_a survives even though it was validated before the missing id was hit.
        assert await uow.chat_message_by_id_query.get_message_by_id(sibling_a.id) is not None

    @pytest.mark.asyncio
    async def test_delete_chat_messages_session_not_found(
        self,
        use_case: DeleteChatMessagesUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> None:
        """Batch delete against a missing session raises SESSION_NOT_FOUND."""
        request = DeleteChatMessagesUseCaseRequest(
            session_id=session_id,
            target_message_id=uuid.uuid4(),
            user_id=user_id,
            expected_revision=1,
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND
        assert uow._committed is False

    @pytest.mark.asyncio
    async def test_delete_chat_messages_access_denied(
        self,
        use_case: DeleteChatMessagesUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Batch delete by a non-owning user raises SESSION_NOT_FOUND."""
        await uow.chat_session_command.create_session(sample_session)
        other_user_id = uuid.uuid4()

        request = DeleteChatMessagesUseCaseRequest(
            session_id=session_id,
            target_message_id=uuid.uuid4(),
            user_id=other_user_id,
            expected_revision=1,
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND
        assert uow._committed is False

    @pytest.mark.asyncio
    async def test_delete_chat_messages_target_belongs_to_other_session_raises_not_found(
        self,
        use_case: DeleteChatMessagesUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """A target message that exists but belongs to a different session is reported as a missing message."""
        await uow.chat_session_command.create_session(sample_session)
        other_session_id = uuid.uuid4()
        foreign_message = self._make_sibling(
            session_id=other_session_id, user_id=user_id, parent_id=None, content="Foreign"
        )
        await uow.chat_message_command.add_session_message(other_session_id, foreign_message)

        assert foreign_message.id is not None
        request = DeleteChatMessagesUseCaseRequest(
            session_id=session_id,
            target_message_id=foreign_message.id,
            user_id=user_id,
            expected_revision=1,
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.MESSAGE_NOT_FOUND
        assert uow._committed is False

    @pytest.mark.asyncio
    async def test_delete_chat_messages_target_missing_from_canonical_siblings_raises_delete_failed(
        self,
        use_case: DeleteChatMessagesUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """If canonical sibling lookup omits the target itself, the mutation fails closed instead of deleting an
        uncontrolled selection."""
        await uow.chat_session_command.create_session(sample_session)
        target = self._make_sibling(session_id=session_id, user_id=user_id, parent_id=None, content="Target")
        await uow.chat_message_command.add_session_message(session_id, target)

        assert target.id is not None

        class _OmitsTargetQueryRepository(StubChatMessageQueryRepository):
            async def list_sibling_message_ids_in_session(
                self, session_id: uuid.UUID, parent_message_id: uuid.UUID | None
            ) -> list[uuid.UUID]:
                siblings = await super().list_sibling_message_ids_in_session(session_id, parent_message_id)
                return [sibling_id for sibling_id in siblings if sibling_id != target.id]

        broken_query = _OmitsTargetQueryRepository()
        broken_query._messages = uow._chat_message_query._messages
        uow._chat_message_query = broken_query

        request = DeleteChatMessagesUseCaseRequest(
            session_id=session_id,
            target_message_id=target.id,
            user_id=user_id,
            expected_revision=1,
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.MESSAGE_DELETE_FAILED
        assert uow._committed is False
