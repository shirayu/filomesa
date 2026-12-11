"""Tests for assistant continuation stream metadata helpers."""

from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig
from filomesa.domain.value_objects.chat_stream_event import DoneEvent, ProviderChunkEvent, StreamMetadataEvent
from filomesa.domain.value_objects.durable_action_contract import DurableControlFrame
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.generation_record import GenerationContextSelection, GenerationRequestSnapshot
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.schemas.responses.streaming import (
    StreamingMetadataResponse,
    streaming_metadata_response_schema,
)
from filomesa.presentation.streaming import serialize_chat_stream_event
from filomesa.usecase.chat.continuation_stream_metadata import (
    StreamMetadata,
    build_persisted_metadata_chunk,
    is_done_chunk,
    is_metadata_chunk,
)
from filomesa.usecase.chat.continuation_streaming import build_replay_response_generator
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedContinuationMessageResult,
    PersistedMutationExecutionEvidence,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationConflictPolicy,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
)
from tests.unit.usecase.chat.continue_assistant_message_helpers import metadata_payloads, text_message


def _evidence(
    *,
    step: PersistedMutationStepKind,
    session_id: uuid.UUID,
    message_id: uuid.UUID,
    revision: int = 2,
) -> PersistedMutationExecutionEvidence:
    return PersistedMutationExecutionEvidence(
        mutation_id=PersistedMutationId.CONTINUE_ASSISTANT_MESSAGE,
        persisted_step_kind=step,
        conflict_policy=PersistedMutationConflictPolicy.RETRY_NOOP,
        source=PersistedMutationRevisionBatonSource.STREAM_METADATA,
        caller_kind=PersistedMutationCallerKind.CHAT_STREAM_CONTINUE_API,
        session_id=session_id,
        session_revision=revision,
        message_id=message_id,
        replayed=False,
    )


def test_stream_metadata_captures_all_metadata_and_ignores_invalid_payloads() -> None:
    metadata = StreamMetadata()
    prompt_config = ChatPromptConfig(history_message_count=3)

    metadata.capture(
        StreamMetadataEvent.model_validate(
            {
                "generation_request": {"model": "gpt-4"},
                "generation_result": {"finish_reason": "stop"},
                "generation_telemetry": {"time_to_first_token_ms": 12},
            }
        ),
        prompt_config,
    )

    assert metadata.generation_request is not None
    assert metadata.generation_request.model == "gpt-4"
    assert metadata.generation_request.chat_prompt_config == prompt_config
    assert metadata.generation_result is not None
    assert metadata.generation_result.finish_reason == "stop"
    assert metadata.generation_telemetry is not None
    assert metadata.generation_telemetry.time_to_first_token_ms == 12
    assert is_metadata_chunk(StreamMetadataEvent.model_validate({"generation_request": {"model": "gpt-4"}}))
    assert not is_metadata_chunk(DoneEvent())

    persisted_message = text_message(
        message_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        role=MessageRole.ASSISTANT,
        text="content",
        parent_id=None,
    )
    chunk = build_persisted_metadata_chunk(
        metadata=metadata,
        persisted_message=persisted_message,
        deleted_source_message_id=None,
    )
    payload = metadata_payloads([serialize_chat_stream_event(chunk)])[0]
    assert payload["generation_telemetry"]["time_to_first_token_ms"] == 12
    assert payload["persisted_chat_message"]["id"] == str(persisted_message.id)
    assert payload["persisted_chat_message"]["parts"] == [
        {"id": str(persisted_message.parts[0].id), "type": "text", "text": "content"}
    ]


@pytest.mark.parametrize(("history_message_count", "selected_message_count"), [(0, 1), (1, 2)])
def test_stream_metadata_rejects_context_selection_inconsistent_with_prompt_config(
    history_message_count: int,
    selected_message_count: int,
) -> None:
    metadata = StreamMetadata(GenerationContextSelection(message_ids=[], selected_message_count=selected_message_count))

    with pytest.raises(ValidationError):
        metadata.capture(
            StreamMetadataEvent(generation_request=GenerationRequestSnapshot(model="gpt-4")),
            ChatPromptConfig(history_message_count=history_message_count),
        )


def test_build_persisted_metadata_chunk_includes_step_keyed_persistence_evidence() -> None:
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    persisted_message = text_message(
        message_id=message_id,
        session_id=session_id,
        user_id=uuid.uuid4(),
        role=MessageRole.ASSISTANT,
        text="content",
        parent_id=None,
    )
    evidence = _evidence(
        step=PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST,
        session_id=session_id,
        message_id=message_id,
    )

    chunk = build_persisted_metadata_chunk(
        metadata=StreamMetadata(),
        persisted_message=persisted_message,
        deleted_source_message_id=None,
        session_revision=2,
        evidence=evidence,
    )

    payload = metadata_payloads([serialize_chat_stream_event(chunk)])[0]
    assert payload["persistence_evidence"]["persisted_step_kind"] == "continuation_message_persist"
    assert payload["persistence_evidence"]["session_revision"] == 2
    assert payload["evidence_by_step"]["continuation_message_persist"]["message_id"] == str(message_id)
    parsed = StreamingMetadataResponse.model_validate(payload)
    assert parsed.persistence_evidence is not None
    assert parsed.persistence_evidence.message_id == message_id
    assert parsed.evidence_by_step is not None
    assert parsed.evidence_by_step[PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST].message_id == message_id


def test_build_persisted_metadata_chunk_can_report_step_evidence_without_legacy_field() -> None:
    """The canonical evidence map can stand alone for multi-step saved-proof consumers."""
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    persisted_message = text_message(
        message_id=message_id,
        session_id=session_id,
        user_id=uuid.uuid4(),
        role=MessageRole.ASSISTANT,
        text="content",
        parent_id=None,
    )
    evidence = _evidence(
        step=PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST,
        session_id=session_id,
        message_id=message_id,
    )

    chunk = build_persisted_metadata_chunk(
        metadata=StreamMetadata(),
        persisted_message=persisted_message,
        deleted_source_message_id=None,
        evidence_by_step=(evidence,),
    )

    payload = metadata_payloads([serialize_chat_stream_event(chunk)])[0]
    assert "persistence_evidence" not in payload
    assert payload["evidence_by_step"]["continuation_message_persist"]["message_id"] == str(message_id)


def test_build_persisted_metadata_chunk_rejects_mapping_evidence_input() -> None:
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    persisted_message = text_message(
        message_id=message_id,
        session_id=session_id,
        user_id=uuid.uuid4(),
        role=MessageRole.ASSISTANT,
        text="content",
        parent_id=None,
    )
    evidence = _evidence(
        step=PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST,
        session_id=session_id,
        message_id=message_id,
    )

    with pytest.raises(AppException) as exc_info:
        build_persisted_metadata_chunk(
            metadata=StreamMetadata(),
            persisted_message=persisted_message,
            deleted_source_message_id=None,
            evidence_by_step={  # pyright: ignore[reportArgumentType]  # Testing runtime mapping rejection
                PersistedMutationStepKind.USER_MESSAGE_PERSIST: evidence
            },
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


def test_build_persisted_metadata_chunk_rejects_duplicate_evidence_for_step() -> None:
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    persisted_message = text_message(
        message_id=message_id,
        session_id=session_id,
        user_id=uuid.uuid4(),
        role=MessageRole.ASSISTANT,
        text="content",
        parent_id=None,
    )
    first = _evidence(
        step=PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST,
        session_id=session_id,
        message_id=message_id,
    )
    second = _evidence(
        step=PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST,
        session_id=session_id,
        message_id=message_id,
        revision=3,
    )

    with pytest.raises(AppException) as exc_info:
        build_persisted_metadata_chunk(
            metadata=StreamMetadata(),
            persisted_message=persisted_message,
            deleted_source_message_id=None,
            evidence_by_step=(first, second),
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


def test_is_done_chunk_ignores_non_data_lines() -> None:
    assert is_done_chunk(DoneEvent())
    assert not is_done_chunk(ProviderChunkEvent(id="id", choices=[], created=0, model="m", object="chunk"))


@pytest.mark.asyncio
async def test_replay_stream_emits_durable_control_before_persisted_metadata() -> None:
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    message = text_message(
        message_id=message_id,
        session_id=session_id,
        user_id=uuid.uuid4(),
        role=MessageRole.ASSISTANT,
        text="replayed",
        parent_id=None,
    )
    result = PersistedContinuationMessageResult(
        message=message,
        deleted_source_message_id=None,
        session_revision=2,
        evidence=_evidence(
            step=PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST,
            session_id=session_id,
            message_id=message_id,
        ),
    )
    frame = DurableControlFrame(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        assistant_message_id=message_id,
        action_kind=DurableActionKind.CONTINUE,
    )

    chunks = [chunk async for chunk in build_replay_response_generator(result, frame)]

    assert serialize_chat_stream_event(chunks[0]) == f"data: {frame.model_dump_json()}\n\n"
    assert metadata_payloads([serialize_chat_stream_event(chunk) for chunk in chunks[1:]])[0]["persisted_chat_message"][
        "id"
    ] == str(message_id)


def test_streaming_metadata_response_schema_inlines_persistence_evidence_contract() -> None:
    schema = streaming_metadata_response_schema()

    assert "$defs" not in schema
    persistence_evidence = schema["properties"]["persistence_evidence"]["anyOf"][0]
    assert persistence_evidence["properties"]["session_id"] == {"type": "string", "format": "uuid"}
    assert "continuation_message_persist" in persistence_evidence["properties"]["persisted_step_kind"]["enum"]
    evidence_by_step = schema["properties"]["evidence_by_step"]["anyOf"][0]
    assert "continuation_message_persist" in evidence_by_step["propertyNames"]["enum"]


def test_build_persisted_metadata_chunk_rejects_message_without_id() -> None:
    persisted_message = text_message(
        message_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        role=MessageRole.ASSISTANT,
        text="content",
        parent_id=None,
    )
    persisted_message.id = None

    with pytest.raises(AppException) as exc_info:
        build_persisted_metadata_chunk(
            metadata=StreamMetadata(),
            persisted_message=persisted_message,
            deleted_source_message_id=None,
        )

    assert exc_info.value.error_code == ChatErrorCode.MESSAGE_NOT_FOUND
