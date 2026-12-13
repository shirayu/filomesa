"""Fixed wire fixtures captured from main commit fcedae767 before stream normalization."""

import uuid
from datetime import UTC, datetime

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ErrorCategory, ServerErrorCode
from filomesa.domain.value_objects.chat_stream_event import (
    ControlEvent,
    DoneEvent,
    ModelLoadingEvent,
    ProviderChunkEvent,
    StreamChoice,
    StreamDelta,
    StreamErrorEvent,
    StreamMetadataEvent,
    StreamUsage,
)
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.durable_action_contract import DurableControlFrame
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.generation_record import (
    FinishReason,
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.streaming_error import StreamingErrorData, StreamingErrorDetail, StreamingErrorType
from filomesa.presentation.streaming import serialize_chat_stream_event
from filomesa.usecase.chat.continuation_stream_metadata import StreamMetadata, build_persisted_metadata_chunk
from filomesa.usecase.common.persisted_mutation_execution import PersistedMutationExecutionEvidence
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationConflictPolicy,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
)


def test_provider_chunk_wire_matches_the_fixed_main_baseline() -> None:
    event = ProviderChunkEvent(
        id="chunk-1",
        choices=[StreamChoice(index=0, delta=StreamDelta(content="Hello"), finish_reason="stop")],
        created=1700000000,
        model="fixture-model",
        object="chat.completion.chunk",
        usage=StreamUsage(prompt_tokens=2, completion_tokens=1, total_tokens=3),
    )

    assert serialize_chat_stream_event(event) == (
        'data: {"id":"chunk-1","choices":[{"delta":{"audio":null,"content":"Hello",'
        '"function_call":null,"refusal":null,"role":null,"tool_calls":null},"index":0,'
        '"finish_reason":"stop","logprobs":null}],"created":1700000000,"model":"fixture-model",'
        '"object":"chat.completion.chunk","moderation":null,"obfuscation":null,"service_tier":null,'
        '"system_fingerprint":null,"usage":{"completion_tokens":1,"prompt_tokens":2,"total_tokens":3,'
        '"completion_tokens_details":null,"prompt_tokens_details":null}}\n\n'
    )


def test_metadata_model_loading_and_done_wire_fixtures() -> None:
    metadata = StreamMetadataEvent(
        generation_request=GenerationRequestSnapshot(model="fixture-model", prompt_length=5),
        generation_result=GenerationResult(finish_reason=FinishReason.STOP),
        generation_telemetry=GenerationTelemetry(started_at=datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC)),
    )

    assert serialize_chat_stream_event(metadata) == (
        'data: {"type": "metadata", "generation_request": {"model": "fixture-model", "prompt_length": 5}, '
        '"generation_result": {"finish_reason": "stop"}, '
        '"generation_telemetry": {"started_at": "2023-11-14T22:13:20Z"}}\n\n'
    )
    assert serialize_chat_stream_event(ModelLoadingEvent(queue_position=2)) == (
        'data: {"type":"model_loading","queue_position":2}\n\n'
    )
    assert serialize_chat_stream_event(ModelLoadingEvent()) == 'data: {"type":"model_loading"}\n\n'
    assert serialize_chat_stream_event(DoneEvent()) == "data: [DONE]\n\n"


def test_error_event_keeps_the_existing_sse_envelope() -> None:
    error = StreamingErrorData(
        error=StreamingErrorDetail(
            type=StreamingErrorType.STREAMING_ERROR,
            detail="boom",
            error_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            error_code=ServerErrorCode.INTERNAL_ERROR,
            category=ErrorCategory.SERVER,
            workflow_error_policy=None,
            timestamp="2023-11-14T22:13:20Z",
        )
    )

    assert serialize_chat_stream_event(StreamErrorEvent(data=error)) == (
        'data: {"error":{"detail":"boom","error_id":"00000000-0000-0000-0000-000000000001",'
        '"request_correlation_id":null,"action_id":null,"session_id":null,"error_code":"error.server.internalError","category":"server","context":null,'
        '"workflow_error_policy":null,"timestamp":"2023-11-14T22:13:20Z","expected_version":null,'
        '"upgrade_required":false,"debug":null,"type":"streaming_error"}}\n\n'
    )


def test_persisted_metadata_wire_matches_the_fixed_main_baseline() -> None:
    message_id = uuid.UUID("10000000-0000-4000-8000-000000000001")
    session_id = uuid.UUID("20000000-0000-4000-8000-000000000002")
    user_id = uuid.UUID("30000000-0000-4000-8000-000000000003")
    message = ChatMessage(
        id=message_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        parts=[
            TextPart(
                id=uuid.UUID("40000000-0000-4000-8000-000000000004"),
                type=ContentPartType.TEXT,
                text="persisted",
            )
        ],
        parent_chat_message_id=None,
        created_at=datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC),
    )
    evidence = PersistedMutationExecutionEvidence(
        mutation_id=PersistedMutationId.CONTINUE_ASSISTANT_MESSAGE,
        persisted_step_kind=PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST,
        conflict_policy=PersistedMutationConflictPolicy.RETRY_NOOP,
        source=PersistedMutationRevisionBatonSource.STREAM_METADATA,
        caller_kind=PersistedMutationCallerKind.CHAT_STREAM_CONTINUE_API,
        session_id=session_id,
        session_revision=7,
        message_id=message_id,
        replayed=False,
    )
    event = build_persisted_metadata_chunk(
        metadata=StreamMetadata(),
        persisted_message=message,
        deleted_source_message_id=None,
        session_revision=7,
        evidence=evidence,
    )

    assert serialize_chat_stream_event(event) == (
        'data: {"type": "metadata", "persisted_chat_message": '
        '{"id": "10000000-0000-4000-8000-000000000001", "role": "assistant", '
        '"parts": [{"id": "40000000-0000-4000-8000-000000000004", "type": "text", "text": "persisted"}], '
        '"session_id": "20000000-0000-4000-8000-000000000002", '
        '"user_id": "30000000-0000-4000-8000-000000000003", "parent_chat_message_id": null, '
        '"continuation_source_message_id": null, "deleted_source_message_id": null, '
        '"edited_source_message_id": null, "created_at": "2023-11-14T22:13:20Z", '
        '"generation_request": null, "generation_result": null, "generation_telemetry": null}, '
        '"persisted_message": {"id": "10000000-0000-4000-8000-000000000001", '
        '"parent_chat_message_id": null, "continuation_source_message_id": null, "deleted_source_message_id": null}, '
        '"session_revision": 7, "evidence_by_step": {"continuation_message_persist": '
        '{"mutation_id": "continue_assistant_message", "persisted_step_kind": "continuation_message_persist", '
        '"conflict_policy": "retry_noop", "source": "stream_metadata", '
        '"caller_kind": "chat_stream_continue_api", "session_id": "20000000-0000-4000-8000-000000000002", '
        '"session_revision": 7, "message_id": "10000000-0000-4000-8000-000000000001", "replayed": false}}, '
        '"persistence_evidence": {"mutation_id": "continue_assistant_message", '
        '"persisted_step_kind": "continuation_message_persist", "conflict_policy": "retry_noop", '
        '"source": "stream_metadata", "caller_kind": "chat_stream_continue_api", '
        '"session_id": "20000000-0000-4000-8000-000000000002", "session_revision": 7, '
        '"message_id": "10000000-0000-4000-8000-000000000001", "replayed": false}}\n\n'
    )


def test_durable_control_frame_wire_matches_the_fixed_main_baseline() -> None:
    event = ControlEvent(
        data=DurableControlFrame(
            action_id=uuid.UUID("50000000-0000-4000-8000-000000000005"),
            request_correlation_id=uuid.UUID("60000000-0000-4000-8000-000000000006"),
            assistant_message_id=uuid.UUID("10000000-0000-4000-8000-000000000001"),
            action_kind=DurableActionKind.CONTINUE,
        )
    )

    assert serialize_chat_stream_event(event) == (
        'data: {"action_id":"50000000-0000-4000-8000-000000000005",'
        '"request_correlation_id":"60000000-0000-4000-8000-000000000006",'
        '"assistant_message_id":"10000000-0000-4000-8000-000000000001","action_kind":"continue"}\n\n'
    )
