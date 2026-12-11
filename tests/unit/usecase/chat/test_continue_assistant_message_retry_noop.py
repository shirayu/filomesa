"""Retry/no-op coverage for assistant continuation persistence."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.content_part_operations import semantic_content_parts
from filomesa.domain.value_objects.generation_record import FinishReason, GenerationResult
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.presentation.streaming import serialize_chat_stream_event
from filomesa.usecase.chat import continuation_message_persistence
from filomesa.usecase.chat.continuation_message_persistence import persist_continuation_message
from filomesa.usecase.chat.continue_assistant_message import (
    ContinueAssistantMessageUseCase,
    ContinueAssistantMessageUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import (
    consume,
    make_usecase,
    metadata_payloads,
    seed_branch,
    stream_delta_factory,
)


@pytest.mark.asyncio
async def test_persist_continuation_message_reuses_existing_assistant_for_completed_retry() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assistant_message_id = uuid.uuid4()
    assert source_assistant.id is not None
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=source_assistant.id,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=assistant_message_id,
        chat_prompt_config=None,
    )

    persisted_result = await persist_continuation_message(
        uow=uow,
        request=request,
        source_message=source_assistant,
        full_content="Original prefix suffix",
        reasoning_content="",
        generation_request=None,
        generation_result=None,
        generation_telemetry=None,
        delete_source_after_continue=False,
    )
    retried_result = await persist_continuation_message(
        uow=uow,
        request=request,
        source_message=source_assistant,
        full_content="Original prefix suffix",
        reasoning_content="",
        generation_request=None,
        generation_result=None,
        generation_telemetry=None,
        delete_source_after_continue=False,
    )

    assert persisted_result.deleted_source_message_id is None
    assert retried_result.deleted_source_message_id is None
    assert persisted_result.session_revision == 2
    assert retried_result.session_revision == 2
    assert retried_result.message == persisted_result.message


@pytest.mark.asyncio
async def test_continue_delete_source_retry_replays_existing_metadata_after_source_was_deleted() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    usecase = make_usecase(uow, provider)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assistant_message_id = uuid.uuid4()
    assert source_assistant.id is not None
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=source_assistant.id,
        user_id=user_id,
        expected_revision=1,
        delete_source_after_continue=True,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=assistant_message_id,
        chat_prompt_config=None,
    )

    first_response = await usecase.execute(request)
    first_chunks = await consume(first_response.completion)
    first_metadata = metadata_payloads(first_chunks)[-1]
    persisted_after_first = await uow.chat_message_by_id_query.get_message_by_id(assistant_message_id)
    assert persisted_after_first is not None
    assert persisted_after_first.deleted_source_message_id == source_assistant.id
    provider.stream_chat_from_messages.reset_mock(side_effect=True)

    replay_response = await usecase.execute(request)
    replay_chunks = await consume(replay_response.completion)
    replay_metadata = metadata_payloads(replay_chunks)[-1]

    provider.stream_chat_from_messages.assert_not_called()
    assert replay_metadata["persisted_message"]["id"] == first_metadata["persisted_message"]["id"]
    assert replay_metadata["persisted_message"]["deleted_source_message_id"] == str(source_assistant.id)
    assert replay_metadata["persistence_evidence"]["replayed"] is True
    assert replay_metadata["persistence_evidence"]["deleted_source_message_id"] == str(source_assistant.id)


@pytest.mark.asyncio
async def test_continue_delete_source_retry_rejects_existing_assistant_without_deleted_source_proof() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    usecase = make_usecase(uow, provider)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assistant_message_id = uuid.uuid4()
    assert source_assistant.id is not None
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=source_assistant.id,
        user_id=user_id,
        expected_revision=1,
        delete_source_after_continue=True,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=assistant_message_id,
        chat_prompt_config=None,
    )

    first_response = await usecase.execute(request)
    await consume(first_response.completion)
    persisted = await uow.chat_message_by_id_query.get_message_by_id(assistant_message_id)
    assert persisted is not None
    persisted.deleted_source_message_id = None
    provider.stream_chat_from_messages.reset_mock(side_effect=True)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(request)

    provider.stream_chat_from_messages.assert_not_called()
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_persist_continuation_message_rejects_mismatched_source_delete_replay_proof(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The persistence boundary rejects a replay proof for any source other than this request."""
    uow = StubUnitOfWork(initialize_session_settlements=True)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assistant_message_id = uuid.uuid4()
    other_source_message_id = uuid.uuid4()
    assert source_assistant.id is not None
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=source_assistant.id,
        user_id=user_id,
        expected_revision=1,
        delete_source_after_continue=True,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=assistant_message_id,
        chat_prompt_config=None,
    )
    await uow.chat_message_command.add_session_message(
        session_id,
        source_assistant.model_copy(
            update={
                "id": assistant_message_id,
                "continuation_source_message_id": None,
                "deleted_source_message_id": other_source_message_id,
            }
        ),
    )

    def accept_wrong_identity(
        existing: ChatMessage,
        candidate: ChatMessage,
        **kwargs: object,
    ) -> ChatMessage:
        del candidate, kwargs
        return existing

    monkeypatch.setattr(
        continuation_message_persistence,
        "ensure_continuation_payload_identity",
        accept_wrong_identity,
    )

    with pytest.raises(AppException) as exc_info:
        await persist_continuation_message(
            uow=uow,
            request=request,
            source_message=source_assistant,
            full_content="Original prefix suffix",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            delete_source_after_continue=True,
        )

    assert exc_info.value.error_code == ChatErrorCode.MESSAGE_NOT_FOUND


async def _first_delete_source_success(
    uow: StubUnitOfWork,
    provider: MagicMock,
    *,
    edited_content: str | None = None,
) -> tuple[ContinueAssistantMessageUseCaseRequest, ChatMessage, ContinueAssistantMessageUseCase]:
    """Run a first delete-source continuation success and return the replayable state."""
    usecase = make_usecase(uow, provider)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assistant_message_id = uuid.uuid4()
    assert source_assistant.id is not None
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=source_assistant.id,
        user_id=user_id,
        expected_revision=1,
        delete_source_after_continue=True,
        edited_content=edited_content,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=assistant_message_id,
        chat_prompt_config=None,
    )
    first_response = await usecase.execute(request)
    await consume(first_response.completion)
    persisted = await uow.chat_message_by_id_query.get_message_by_id(assistant_message_id)
    assert persisted is not None
    assert persisted.deleted_source_replay_snapshot is not None
    provider.stream_chat_from_messages.reset_mock(side_effect=True)
    return request, persisted, usecase


@pytest.mark.parametrize(
    ("initial_edited_content", "replay_edited_content"),
    [
        pytest.param("Edited prefix", "Edited", id="shorter-prefix"),
        pytest.param("Edited prefix", "Different prefix", id="unrelated-prefix"),
        pytest.param("Edited prefix", None, id="edited-to-unedited"),
    ],
)
@pytest.mark.asyncio
async def test_continue_delete_source_replay_rejects_changed_effective_source_identity(
    initial_edited_content: str | None,
    replay_edited_content: str | None,
) -> None:
    """A replay request must exactly preserve the initial effective source identity."""
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    request, _, usecase = await _first_delete_source_success(
        uow,
        provider,
        edited_content=initial_edited_content,
    )

    changed_request = request.model_copy(update={"edited_content": replay_edited_content})

    await _assert_replay_rejected(usecase, provider, changed_request, ValidationErrorCode.FIELD_INVALID)


@pytest.mark.asyncio
async def test_continue_delete_source_replay_accepts_same_edited_source_identity() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    request, _, usecase = await _first_delete_source_success(
        uow,
        provider,
        edited_content="Edited prefix",
    )

    replay_response = await usecase.execute(request)
    replay_chunks = await consume(replay_response.completion)

    provider.stream_chat_from_messages.assert_not_called()
    assert metadata_payloads(replay_chunks)[-1]["persistence_evidence"]["replayed"] is True


async def _assert_replay_rejected(
    usecase: ContinueAssistantMessageUseCase,
    provider: MagicMock,
    request: ContinueAssistantMessageUseCaseRequest,
    expected_error_code: object,
) -> None:
    with pytest.raises(AppException) as exc_info:
        await usecase.execute(request)
    provider.stream_chat_from_messages.assert_not_called()
    assert exc_info.value.error_code == expected_error_code


@pytest.mark.asyncio
async def test_continue_delete_source_replay_rejects_row_without_snapshot_proof() -> None:
    """Marker-only rows from older persisted baselines fail closed."""
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    request, persisted, usecase = await _first_delete_source_success(uow, provider)

    persisted.deleted_source_replay_snapshot = None

    await _assert_replay_rejected(usecase, provider, request, ChatErrorCode.MESSAGE_NOT_FOUND)


@pytest.mark.asyncio
async def test_continue_delete_source_replay_rejects_snapshot_for_wrong_deleted_source_id() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    request, persisted, usecase = await _first_delete_source_success(uow, provider)

    snapshot = persisted.deleted_source_replay_snapshot
    assert snapshot is not None
    persisted.deleted_source_replay_snapshot = snapshot.model_copy(update={"source_message_id": uuid.uuid4()})

    await _assert_replay_rejected(usecase, provider, request, ValidationErrorCode.FIELD_INVALID)


@pytest.mark.asyncio
async def test_continue_delete_source_replay_rejects_wrong_parent() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    request, persisted, usecase = await _first_delete_source_success(uow, provider)

    persisted.parent_chat_message_id = uuid.uuid4()

    await _assert_replay_rejected(usecase, provider, request, ValidationErrorCode.FIELD_INVALID)


@pytest.mark.asyncio
async def test_continue_delete_source_replay_rejects_wrong_source_payload() -> None:
    """A recorded source payload that cannot reproduce the continuation prefix is rejected."""
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    request, persisted, usecase = await _first_delete_source_success(uow, provider)

    snapshot = persisted.deleted_source_replay_snapshot
    assert snapshot is not None
    tampered_source = snapshot.source.model_copy(
        update={
            "semantic_parts": semantic_content_parts(
                [TextPart(type=ContentPartType.TEXT, text="Different source payload")]
            )
        }
    )
    persisted.deleted_source_replay_snapshot = snapshot.model_copy(update={"source": tampered_source})

    await _assert_replay_rejected(usecase, provider, request, ValidationErrorCode.FIELD_INVALID)


@pytest.mark.asyncio
async def test_continue_delete_source_replay_rejects_wrong_continuation_parts() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    request, persisted, usecase = await _first_delete_source_success(uow, provider)

    persisted.parts = [TextPart(type=ContentPartType.TEXT, text="Tampered continuation result")]

    await _assert_replay_rejected(usecase, provider, request, ValidationErrorCode.FIELD_INVALID)


@pytest.mark.asyncio
async def test_continue_delete_source_replay_rejects_wrong_generation_snapshot() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    request, persisted, usecase = await _first_delete_source_success(uow, provider)

    persisted.generation_result = GenerationResult(finish_reason=FinishReason.LENGTH)

    await _assert_replay_rejected(usecase, provider, request, ValidationErrorCode.FIELD_INVALID)


@pytest.mark.asyncio
async def test_continue_delete_source_replay_rejects_outside_retry_window() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    request, _, usecase = await _first_delete_source_success(uow, provider)

    outside_request = request.model_copy(update={"expected_revision": 5})

    await _assert_replay_rejected(usecase, provider, outside_request, ChatErrorCode.SESSION_REVISION_CONFLICT)


@pytest.mark.asyncio
async def test_continue_delete_source_replay_metadata_never_exposes_snapshot() -> None:
    """The replay proof stays backend-internal: no SSE frame may carry the snapshot field."""
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    request, _, usecase = await _first_delete_source_success(uow, provider)

    replay_response = await usecase.execute(request)
    replay_chunks = await consume(replay_response.completion)

    assert metadata_payloads(replay_chunks)[-1]["persistence_evidence"]["replayed"] is True
    assert all("deleted_source_replay_snapshot" not in serialize_chat_stream_event(chunk) for chunk in replay_chunks)


@pytest.mark.asyncio
async def test_continue_delete_source_retry_rejects_existing_message_with_wrong_payload_shape() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    usecase = make_usecase(uow, provider)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assistant_message_id = uuid.uuid4()
    assert source_assistant.id is not None
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=source_assistant.id,
        user_id=user_id,
        expected_revision=1,
        delete_source_after_continue=True,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=assistant_message_id,
        chat_prompt_config=None,
    )

    first_response = await usecase.execute(request)
    await consume(first_response.completion)
    persisted = await uow.chat_message_by_id_query.get_message_by_id(assistant_message_id)
    assert persisted is not None
    persisted.role = MessageRole.USER
    persisted.continuation_source_message_id = source_assistant.id
    provider.stream_chat_from_messages.reset_mock(side_effect=True)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(request)

    provider.stream_chat_from_messages.assert_not_called()
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
