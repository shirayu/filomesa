"""Use case for saving chat messages to a session."""

from __future__ import annotations

from datetime import UTC, datetime

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.generation_record import GenerationFailureSource
from filomesa.domain.value_objects.identifiers import (
    MessageId,
    SessionId,
    SessionRevision,
    UserId,
    generate_message_id,
    generate_session_id,
)
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.save_chat_messages_runtime_selection import (
    initialize_new_session_runtime_selection,
    settle_existing_session_runtime_leaf,
)
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.chat import (
    get_existing_message_by_id,
    get_session_for_user,
    save_prepared_messages,
    validate_parent_relationships,
    validate_text_attachment_limits,
)
from filomesa.usecase.common.chat_message_identity import ensure_same_persisted_message_payload
from filomesa.usecase.common.decision_series import ensure_decision_series_after
from filomesa.usecase.common.media_part_metadata import MediaPartMetadataMap, load_media_part_metadata
from filomesa.usecase.common.persisted_mutation_command_execution import execute_create_only_session_mutation
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedMutationExecutionContext,
    PersistedMutationExecutionEvidence,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
    PersistedSessionCreateIntent,
)
from filomesa.usecase.common.persisted_mutation_retry_execution import execute_existing_session_save_mutation
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class SaveChatMessagesUseCaseRequest(UseCaseRequest):
    """Request for saving chat messages."""

    messages: list[ChatMessage]
    user_id: UserId
    session_id: SessionId | None = None
    session_title: str | None = None
    expected_revision: SessionRevision | None = None
    caller_kind: PersistedMutationCallerKind
    create_intent: PersistedSessionCreateIntent = PersistedSessionCreateIntent.SAVE


class SaveChatMessagesUseCaseResponse(UseCaseResponse):
    """Response for saving chat messages."""

    session: ChatSession
    saved_messages: list[ChatMessage]
    media_part_metadata: MediaPartMetadataMap
    evidence: PersistedMutationExecutionEvidence


class SaveChatMessagesUseCase(BaseUseCase[SaveChatMessagesUseCaseRequest, SaveChatMessagesUseCaseResponse]):
    """Use case for saving chat messages.

    Handles the complete business workflow for saving messages:
    1. Creates new session if session_id is not provided
    2. Uses existing session if session_id is provided
    3. Promotes pending media outside the database transaction
    4. Saves all messages to the session
    5. Returns the session and saved messages

    Transaction management:
    - Uses UnitOfWork pattern to ensure all operations are atomic
    - All database operations commit together or rollback on failure
    - Compensates media promotions if DB transaction fails
    """

    def __init__(
        self,
        unit_of_work: UnitOfWorkInterface,
        storage: MediaStorageInterface,
        media_settings: MediaSettings,
    ):
        """Initialize with Unit of Work, media storage, and media settings."""
        self._uow = unit_of_work
        self._storage = storage
        self._media_settings = media_settings

    async def execute(self, request: SaveChatMessagesUseCaseRequest) -> SaveChatMessagesUseCaseResponse:
        """Execute the save chat messages use case.

        Args:
            request: The save chat messages request

        Returns:
            The save chat messages response with session and saved messages

        Raises:
            AppException: If session creation or message save fails
        """
        if request.session_id is not None and not request.messages:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "messages must contain at least one message when updating an existing chat session.",
            )

        # 1. Separate existing and new messages outside transaction
        saved_messages, existing_message_pairs, prepared_messages = await self._separate_messages(request)

        # 2. Assign IDs and timestamps to new messages (no media promotion needed)
        current_time = datetime.now(UTC)
        final_new_messages: list[ChatMessage] = []
        for msg in prepared_messages:
            message_id: MessageId = msg.id or generate_message_id()
            created_at = msg.created_at or current_time
            # The caller's document is never proof that the server observed the failure.
            generation_result = msg.generation_result and msg.generation_result.with_failure_source(
                GenerationFailureSource.CLIENT_REPORTED
            )
            final_new_messages.append(
                msg.model_copy(
                    update={
                        "id": message_id,
                        "created_at": created_at,
                        "generation_result": generation_result,
                    }
                )
            )

        # 3. Save to database within transaction
        updated_session, persisted_messages, evidence = await self._persist_to_database(
            request,
            final_new_messages,
            existing_message_pairs=existing_message_pairs,
        )

        all_saved_messages = [*saved_messages, *persisted_messages]
        # Read after commit: a metadata failure must not roll back the committed mutation.
        async with self._uow:
            media_part_metadata = await load_media_part_metadata(self._uow, request.user_id, all_saved_messages)

        return SaveChatMessagesUseCaseResponse(
            session=updated_session,
            saved_messages=all_saved_messages,
            media_part_metadata=media_part_metadata,
            evidence=evidence,
        )

    async def _separate_messages(
        self, request: SaveChatMessagesUseCaseRequest
    ) -> tuple[list[ChatMessage], list[tuple[ChatMessage, ChatMessage]], list[ChatMessage]]:
        """Separate request messages into existing ones in DB and new ones."""
        saved_messages: list[ChatMessage] = []
        existing_message_pairs: list[tuple[ChatMessage, ChatMessage]] = []
        prepared_messages: list[ChatMessage] = []

        async with self._uow:
            for message in request.messages:
                existing_message = await get_existing_message_by_id(self._uow, message, request.session_id)
                if existing_message is not None:
                    assert existing_message.id is not None
                    assert request.session_id is not None
                    saved_messages.append(existing_message)
                    existing_message_pairs.append((existing_message, message))
                else:
                    prepared_messages.append(message)
        return saved_messages, existing_message_pairs, prepared_messages

    async def _persist_to_database(
        self,
        request: SaveChatMessagesUseCaseRequest,
        prepared_messages: list[ChatMessage],
        *,
        existing_message_pairs: list[tuple[ChatMessage, ChatMessage]],
    ) -> tuple[ChatSession, list[ChatMessage], PersistedMutationExecutionEvidence]:
        """Perform transactional database operations and save messages."""
        async with self._uow:
            session_result = None
            if request.session_id is None:
                if request.expected_revision is not None:
                    raise AppException(
                        ValidationErrorCode.FIELD_INVALID,
                        "expected_revision is only valid for existing chat sessions",
                    )
                if request.create_intent == PersistedSessionCreateIntent.IMPORT:
                    create_execution = PersistedMutationExecutionContext(
                        mutation_id=PersistedMutationId.IMPORT_SESSION,
                        caller_kind=request.caller_kind,
                        persisted_step_kind=PersistedMutationStepKind.SESSION_IMPORT_CREATE,
                        evidence_source=PersistedMutationRevisionBatonSource.CREATED_SESSION,
                    )
                else:
                    create_execution = PersistedMutationExecutionContext(
                        mutation_id=PersistedMutationId.CREATE_SESSION,
                        caller_kind=request.caller_kind,
                        persisted_step_kind=PersistedMutationStepKind.SESSION_CREATE,
                        evidence_source=PersistedMutationRevisionBatonSource.CREATED_SESSION,
                    )

                async def create_session() -> ChatSession:
                    return await self._uow.chat_session_command.create_session(
                        ChatSession.create(
                            session_id=generate_session_id(),
                            user_id=request.user_id,
                            title=request.session_title,
                        )
                    )

                session_result = await execute_create_only_session_mutation(
                    create_execution,
                    command=create_session,
                )
                session = session_result.session
            else:
                session = await get_session_for_user(
                    self._uow.chat_session_query,
                    request.session_id,
                    request.user_id,
                )
                if request.expected_revision is None:
                    raise AppException(
                        ValidationErrorCode.FIELD_REQUIRED,
                        "expected_revision is required for existing chat session mutation",
                    )
                if request.session_title is not None and request.session_title != session.title:
                    raise AppException(
                        ValidationErrorCode.FIELD_INVALID,
                        "session_title cannot update an existing chat session through message save.",
                    )

            # Set session details on final new messages
            final_new_messages: list[ChatMessage] = [
                msg.model_copy(update={"session_id": session.id, "user_id": request.user_id})
                for msg in prepared_messages
            ]

            self._validate_prepared_messages(final_new_messages, existing_message_pairs)
            await ensure_decision_series_after(
                self._uow, session.id, final_new_messages, persisted=session_result is None
            )

            if session_result is not None:
                persisted_messages = await save_prepared_messages(self._uow, session.id, final_new_messages)
                await initialize_new_session_runtime_selection(self._uow, session.id, persisted_messages)
                await self._uow.commit()
                return session, persisted_messages, session_result.evidence

            assert request.expected_revision is not None

            def ensure_payload_identity(existing: ChatMessage, candidate: ChatMessage) -> ChatMessage:
                assert existing.id is not None
                return ensure_same_persisted_message_payload(
                    existing,
                    candidate,
                    session_id=session.id,
                    user_id=request.user_id,
                    message_id=existing.id,
                    mismatch_message="message_id already exists with a different persisted payload.",
                )

            async def persist_messages() -> list[ChatMessage]:
                return await save_prepared_messages(self._uow, session.id, final_new_messages)

            save_result = await execute_existing_session_save_mutation(
                PersistedMutationExecutionContext(
                    mutation_id=PersistedMutationId.SAVE_MESSAGES,
                    caller_kind=request.caller_kind,
                    persisted_step_kind=PersistedMutationStepKind.MESSAGE_SAVE,
                    evidence_source=PersistedMutationRevisionBatonSource.UPDATED_SESSION,
                ),
                uow=self._uow,
                session=session,
                expected_revision=request.expected_revision,
                existing_message_pairs=existing_message_pairs,
                payload_identity_provider=ensure_payload_identity,
                command=persist_messages,
                has_new_messages=bool(final_new_messages),
            )
            await settle_existing_session_runtime_leaf(
                self._uow,
                session_id=session.id,
                expected_revision=request.expected_revision,
                session_revision=save_result.session.revision,
                persisted_messages=save_result.persisted_messages,
            )

            await self._uow.commit()
            return save_result.session, save_result.persisted_messages, save_result.evidence

    def _validate_prepared_messages(
        self,
        final_new_messages: list[ChatMessage],
        existing_message_pairs: list[tuple[ChatMessage, ChatMessage]],
    ) -> None:
        """Validate parent relationships (parents may resolve into existing_message_pairs) and attachment limits."""
        resolvable_external_ids: frozenset[MessageId] = frozenset(
            existing_message.id for existing_message, _ in existing_message_pairs if existing_message.id is not None
        )
        validate_parent_relationships(final_new_messages, resolvable_external_ids=resolvable_external_ids)
        for msg in final_new_messages:
            validate_text_attachment_limits(msg, self._media_settings)
