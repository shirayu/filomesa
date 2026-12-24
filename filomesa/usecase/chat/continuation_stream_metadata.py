"""SSE metadata helpers for assistant continuation."""

from __future__ import annotations

from typing import cast

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig
from filomesa.domain.value_objects.chat_stream_event import (
    ChatStreamEvent,
    PersistedChatMessageEventPayload,
    PersistedMessageReference,
    StreamMetadataEvent,
)
from filomesa.domain.value_objects.generation_record import (
    GenerationContextSelection,
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionRevision
from filomesa.usecase.chat.persisted_chat_message_stream_payload import PersistedChatMessageStreamPayload
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedMutationEvidenceInput,
    PersistedMutationExecutionEvidence,
    build_persisted_mutation_evidence_by_step,
)


class StreamMetadata:
    """Latest generation metadata observed in typed provider events."""

    def __init__(
        self,
        context_selection: GenerationContextSelection | None = None,
        chat_prompt_config: ChatPromptConfig | None = None,
    ) -> None:
        self.context_selection = context_selection
        self.generation_request = (
            GenerationRequestSnapshot(
                chat_prompt_config=chat_prompt_config,
                context_selection=context_selection,
            )
            if context_selection is not None or chat_prompt_config is not None
            else None
        )
        self.generation_result: GenerationResult | None = None
        self.generation_telemetry: GenerationTelemetry | None = None

    def ensure_generation_request(self, requested: GenerationRequestSnapshot | None) -> None:
        """Name the requested model when the provider ended before it reported any request metadata."""
        current = self.generation_request
        if requested is None or (current is not None and current.model is not None):
            return
        self.generation_request = requested.with_context_provenance(
            chat_prompt_config=current.chat_prompt_config if current is not None else None,
            context_selection=self.context_selection,
        )

    def capture(self, event: ChatStreamEvent, chat_prompt_config: ChatPromptConfig | None) -> None:
        if not isinstance(event, StreamMetadataEvent):
            return
        if event.generation_request is not None:
            self.generation_request = event.generation_request.with_context_provenance(
                chat_prompt_config=chat_prompt_config,
                context_selection=self.context_selection,
            )
        if event.generation_result is not None:
            self.generation_result = event.generation_result
        if event.generation_telemetry is not None:
            self.generation_telemetry = event.generation_telemetry


def is_done_chunk(event: ChatStreamEvent) -> bool:
    """Return whether an event is the terminal DONE marker."""
    return event.kind == "done"


def is_metadata_chunk(event: ChatStreamEvent) -> bool:
    """Return whether a provider event carries generation metadata."""
    return isinstance(event, StreamMetadataEvent)


def build_persisted_metadata_chunk(
    *,
    metadata: StreamMetadata,
    persisted_message: ChatMessage,
    deleted_source_message_id: MessageId | None,
    session_revision: SessionRevision | None = None,
    evidence: PersistedMutationExecutionEvidence | None = None,
    evidence_by_step: PersistedMutationEvidenceInput | None = None,
) -> StreamMetadataEvent:
    """Build the final continuation metadata frame with canonical persisted IDs."""
    message_id = persisted_message.id
    if message_id is None:
        raise AppException(ChatErrorCode.MESSAGE_NOT_FOUND, "Persisted continuation message has no ID")
    payload: dict[str, object] = {}
    if metadata.generation_request is not None:
        generation_request = persisted_message.generation_request or metadata.generation_request
        payload["generation_request"] = generation_request.model_dump(mode="json", exclude_none=True)
    if metadata.generation_result is not None:
        generation_result = persisted_message.generation_result or metadata.generation_result
        payload["generation_result"] = generation_result.model_dump(mode="json", exclude_none=True)
    if metadata.generation_telemetry is not None:
        generation_telemetry = persisted_message.generation_telemetry or metadata.generation_telemetry
        payload["generation_telemetry"] = generation_telemetry.model_dump(mode="json", exclude_none=True)
    persisted_payload = PersistedChatMessageStreamPayload.from_message(persisted_message)
    evidence_payload = _persistence_evidence_payload(evidence=evidence, evidence_by_step=evidence_by_step)
    return StreamMetadataEvent(
        generation_request=GenerationRequestSnapshot.model_validate(payload["generation_request"])
        if "generation_request" in payload
        else None,
        generation_result=GenerationResult.model_validate(payload["generation_result"])
        if "generation_result" in payload
        else None,
        generation_telemetry=GenerationTelemetry.model_validate(payload["generation_telemetry"])
        if "generation_telemetry" in payload
        else None,
        persisted_chat_message=PersistedChatMessageEventPayload.model_validate(persisted_payload.model_dump()),
        persisted_message=PersistedMessageReference(
            id=message_id,
            parent_chat_message_id=persisted_message.parent_chat_message_id,
            continuation_source_message_id=persisted_message.continuation_source_message_id,
            deleted_source_message_id=deleted_source_message_id,
        ),
        session_revision=session_revision,
        persistence_evidence=cast(
            dict[str, str | int | bool | None] | None,
            evidence_payload.get("persistence_evidence"),
        ),
        evidence_by_step=cast(
            dict[str, dict[str, str | int | bool | None]] | None,
            evidence_payload.get("evidence_by_step"),
        ),
    )


def _persistence_evidence_payload(
    *,
    evidence: PersistedMutationExecutionEvidence | None,
    evidence_by_step: PersistedMutationEvidenceInput | None,
) -> dict[str, object]:
    resolved_evidence_by_step = build_persisted_mutation_evidence_by_step(evidence_by_step)
    if evidence is not None:
        resolved_evidence_by_step = build_persisted_mutation_evidence_by_step(
            (*resolved_evidence_by_step.values(), evidence)
        )
    if not resolved_evidence_by_step:
        return {}
    payload: dict[str, object] = {
        "evidence_by_step": {
            step.value: runtime_evidence.model_dump(mode="json", exclude_none=True)
            for step, runtime_evidence in resolved_evidence_by_step.items()
        }
    }
    if evidence is not None:
        payload["persistence_evidence"] = evidence.model_dump(mode="json", exclude_none=True)
    return payload
