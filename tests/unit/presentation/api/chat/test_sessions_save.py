"""Tests for save chat session endpoint."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot, GenerationResult, TokenUsage
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.api.chat_session_mutations import (
    import_chat_session,
    save_chat_session,
    update_chat_session_messages,
)
from filomesa.presentation.schemas.export import ChatPortableImportRequest, ChatPortableImportSession, ExportInfo
from filomesa.presentation.schemas.requests.chat import (
    CreateChatSessionRequest,
    SaveChatMessageRequest,
    UpdateChatSessionMessagesRequest,
)
from filomesa.usecase.chat.save_chat_messages import SaveChatMessagesUseCase, SaveChatMessagesUseCaseResponse
from filomesa.usecase.common.persisted_mutation_execution import PersistedMutationExecutionEvidence
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationConflictPolicy,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
    PersistedSessionCreateIntent,
)
from tests.factories import make_typed_double
from tests.unit.stubs.message_factory import make_text_message


def _create_evidence(session: ChatSession) -> PersistedMutationExecutionEvidence:
    return PersistedMutationExecutionEvidence(
        mutation_id=PersistedMutationId.CREATE_SESSION,
        persisted_step_kind=PersistedMutationStepKind.SESSION_CREATE,
        conflict_policy=PersistedMutationConflictPolicy.CREATE_ONLY,
        source=PersistedMutationRevisionBatonSource.CREATED_SESSION,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session.id,
        session_revision=session.revision,
        replayed=False,
    )


class TestSaveChatSessionEndpoint:
    """Tests for save_chat_session endpoint."""

    @pytest.fixture
    def mock_save_chat_messages_usecase(self) -> SaveChatMessagesUseCase:
        """Mock SaveChatMessagesUseCase."""
        return make_typed_double(SaveChatMessagesUseCase)

    @pytest.fixture
    def sample_session(self, sample_user: User) -> ChatSession:
        """Sample session returned from use case."""
        now = datetime.now(UTC)
        assert sample_user.id is not None
        return ChatSession(
            id=uuid.uuid4(),
            user_id=sample_user.id,
            title="Saved session",
            created_at=now,
            last_activity=now,
        )

    @pytest.fixture
    def sample_save_request(self) -> CreateChatSessionRequest:
        """Sample CreateChatSessionRequest payload."""
        generation_request = GenerationRequestSnapshot(model="mixtral")
        generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=128))
        root_id = uuid.uuid4()
        created_at = datetime.now(UTC)
        return CreateChatSessionRequest(
            session_title="Brand new session",
            messages=[
                SaveChatMessageRequest(
                    id=root_id,
                    role=MessageRole.USER,
                    parts=[TextPart(type=ContentPartType.TEXT, text="Hello")],
                    generation_request=generation_request,
                    generation_result=generation_result,
                    created_at=created_at,
                ),
                SaveChatMessageRequest(
                    role=MessageRole.ASSISTANT,
                    parts=[TextPart(type=ContentPartType.TEXT, text="Hi!")],
                    parent_chat_message_id=root_id,
                    created_at=created_at,
                ),
            ],
        )

    @pytest.fixture
    def sample_saved_messages(self, sample_session: ChatSession, sample_user: User) -> list[ChatMessage]:
        """Sample messages returned from the use case."""
        assert sample_user.id is not None
        m1 = make_text_message(
            MessageRole.USER, "Hello", message_id=uuid.uuid4(), session_id=sample_session.id, user_id=sample_user.id
        )
        m1.generation_request = GenerationRequestSnapshot(model="mixtral")
        m1.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=128))
        m1.created_at = datetime.now(UTC)
        m2 = make_text_message(
            MessageRole.ASSISTANT, "Hi!", message_id=uuid.uuid4(), session_id=sample_session.id, user_id=sample_user.id
        )
        m2.generation_request = GenerationRequestSnapshot(model="mixtral")
        m2.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=32))
        m2.created_at = datetime.now(UTC)
        return [m1, m2]

    @pytest.mark.asyncio
    async def test_save_chat_session_converts_messages(
        self,
        mock_save_chat_messages_usecase: AsyncMock,
        sample_user: User,
        sample_session: ChatSession,
        sample_save_request: CreateChatSessionRequest,
        sample_saved_messages: list[ChatMessage],
    ) -> None:
        """Ensure CreateChatSessionRequest messages become domain ChatMessage objects."""
        mock_save_chat_messages_usecase.execute.return_value = SaveChatMessagesUseCaseResponse(
            media_part_metadata={},
            session=sample_session,
            saved_messages=sample_saved_messages,
            evidence=_create_evidence(sample_session),
        )

        response = await save_chat_session(sample_save_request, sample_user, mock_save_chat_messages_usecase)

        assert response.session.id == sample_session.id
        assert response.saved_message_count == len(sample_saved_messages)
        assert len(response.saved_messages) == len(sample_saved_messages)
        mock_save_chat_messages_usecase.execute.assert_awaited_once()

        usecase_request = mock_save_chat_messages_usecase.execute.await_args[0][0]
        assert usecase_request.user_id == sample_user.id
        assert usecase_request.session_id is None
        assert usecase_request.expected_revision is None
        assert usecase_request.session_title == sample_save_request.session_title
        assert usecase_request.create_intent == PersistedSessionCreateIntent.SAVE
        assert usecase_request.caller_kind == PersistedMutationCallerKind.CHAT_SESSION_SAVE_API
        assert len(usecase_request.messages) == len(sample_save_request.messages)

        first_domain_message = usecase_request.messages[0]
        assert isinstance(first_domain_message, ChatMessage)
        assert first_domain_message.role == sample_save_request.messages[0].role
        assert first_domain_message.parts == sample_save_request.messages[0].parts
        assert first_domain_message.text_content == "Hello"
        assert first_domain_message.generation_request == sample_save_request.messages[0].generation_request
        assert first_domain_message.generation_result == sample_save_request.messages[0].generation_result
        assert first_domain_message.parent_chat_message_id == sample_save_request.messages[0].parent_chat_message_id
        assert first_domain_message.created_at == sample_save_request.messages[0].created_at

        second_domain_message = usecase_request.messages[1]
        assert second_domain_message.parent_chat_message_id == sample_save_request.messages[1].parent_chat_message_id
        assert second_domain_message.created_at == sample_save_request.messages[1].created_at

    @pytest.mark.asyncio
    async def test_import_chat_session_uses_import_create_intent(
        self,
        mock_save_chat_messages_usecase: AsyncMock,
        sample_user: User,
        sample_session: ChatSession,
        sample_save_request: CreateChatSessionRequest,
        sample_saved_messages: list[ChatMessage],
    ) -> None:
        """Import creates keep a distinct backend mutation policy id."""
        mock_save_chat_messages_usecase.execute.return_value = SaveChatMessagesUseCaseResponse(
            media_part_metadata={},
            session=sample_session,
            saved_messages=sample_saved_messages,
            evidence=_create_evidence(sample_session),
        )

        await import_chat_session(
            ChatPortableImportRequest(
                export_info=ExportInfo(exported_at=datetime.now(UTC)),
                session=ChatPortableImportSession(title=sample_save_request.session_title),
                messages=sample_save_request.messages,
            ),
            sample_user,
            mock_save_chat_messages_usecase,
        )

        usecase_request = mock_save_chat_messages_usecase.execute.await_args[0][0]
        assert usecase_request.create_intent == PersistedSessionCreateIntent.IMPORT
        assert usecase_request.caller_kind == PersistedMutationCallerKind.CHAT_SESSION_IMPORT_API

    @pytest.mark.asyncio
    async def test_update_chat_session_messages_uses_path_session_and_required_revision(
        self,
        mock_save_chat_messages_usecase: AsyncMock,
        sample_user: User,
        sample_session: ChatSession,
        sample_saved_messages: list[ChatMessage],
    ) -> None:
        """Ensure existing save request shape is owned by the path and expected revision body field."""
        message = SaveChatMessageRequest(
            role=MessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text="Follow-up")],
            created_at=datetime.now(UTC),
        )
        request = UpdateChatSessionMessagesRequest(expected_revision=sample_session.revision, messages=[message])
        mock_save_chat_messages_usecase.execute.return_value = SaveChatMessagesUseCaseResponse(
            media_part_metadata={},
            session=sample_session,
            saved_messages=sample_saved_messages,
            evidence=_create_evidence(sample_session),
        )

        response = await update_chat_session_messages(
            sample_session.id,
            request,
            sample_user,
            mock_save_chat_messages_usecase,
        )

        assert response.session.id == sample_session.id
        usecase_request = mock_save_chat_messages_usecase.execute.await_args[0][0]
        assert usecase_request.session_id == sample_session.id
        assert usecase_request.expected_revision == sample_session.revision
        assert usecase_request.session_title is None
        assert usecase_request.caller_kind == PersistedMutationCallerKind.CHAT_SESSION_SAVE_API
