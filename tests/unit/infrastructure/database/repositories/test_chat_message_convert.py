"""Unit tests for ChatMessageRepositoryImpl._convert_message_to_domain_entity."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ExternalApiErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import TextPart, UnknownPart
from filomesa.domain.value_objects.generation_record import (
    FinishReason,
    GenerationFailure,
    GenerationFailureSource,
    GenerationTelemetry,
    PartTelemetry,
    PartTransitionKind,
    StreamFailurePhase,
)
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.models import MessageRole as InfraMessageRole
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl


def _make_repo() -> ChatMessageRepositoryImpl:
    session = AsyncMock(spec=AsyncSession)
    return ChatMessageRepositoryImpl(session)


def _base_infra_message(**overrides: object) -> InfraChatMessage:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "session_id": uuid.uuid4(),
        "user_id": uuid.uuid4(),
        "role": InfraMessageRole.USER,
        "parts": [{"type": "text", "text": "hello"}],
        "text_content": "hello",
        "generation_request": None,
        "generation_result": None,
        "generation_telemetry": None,
        "continuation_source_message_id": None,
        "edited_source_message_id": None,
        "parent_chat_message_id": None,
        "created_at": datetime.now(UTC),
    }
    defaults.update(overrides)
    return InfraChatMessage(**defaults)  # pyright: ignore[reportArgumentType]


def test_convert_message_with_dict_text_part() -> None:
    """Standard path: JSONB returns dicts; text parts are reconstructed from dict."""
    repo = _make_repo()
    infra_msg = _base_infra_message(parts=[{"type": "text", "text": "world"}])

    result = repo._convert_message_to_domain_entity(infra_msg)

    assert len(result.parts) == 1
    assert isinstance(result.parts[0], TextPart)
    assert result.parts[0].text == "world"


def test_convert_message_with_textpart_dict_in_parts() -> None:
    """Parts list contains a text dict with an explicit id; id is preserved through normalize."""
    repo = _make_repo()
    part_id = uuid.uuid4()
    infra_msg = _base_infra_message(parts=[{"type": "text", "text": "pre-built", "id": str(part_id)}])

    result = repo._convert_message_to_domain_entity(infra_msg)

    assert len(result.parts) == 1
    assert isinstance(result.parts[0], TextPart)
    assert result.parts[0].text == "pre-built"
    assert result.parts[0].id == part_id


def test_convert_message_unknown_part_type_is_preserved() -> None:
    repo = _make_repo()
    infra_msg = _base_infra_message(parts=[{"type": "future_part", "payload": "preserved"}])

    result = repo._convert_message_to_domain_entity(infra_msg)

    assert isinstance(result.parts[0], UnknownPart)
    dumped = result.parts[0].model_dump()
    # id is backfilled by normalize_part_ids; verify the original payload fields are intact
    assert dumped["type"] == "future_part"
    assert dumped["payload"] == "preserved"
    assert "id" in dumped  # stable id is always present


def test_convert_message_role_and_ids_are_preserved() -> None:
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    parent_id = uuid.uuid4()
    repo = _make_repo()
    infra_msg = _base_infra_message(
        role=InfraMessageRole.ASSISTANT,
        session_id=session_id,
        user_id=user_id,
        parent_chat_message_id=parent_id,
    )

    result = repo._convert_message_to_domain_entity(infra_msg)

    assert result.role == DomainMessageRole.ASSISTANT
    assert result.session_id == session_id
    assert result.user_id == user_id
    assert result.parent_chat_message_id == parent_id


def test_convert_message_reads_provider_options_from_generation_snapshot() -> None:
    expected = {"chat_template_kwargs": {"template": "x" * 2048, "rows": ["a" * 512, "b"]}}
    infra_msg = _base_infra_message(
        role=InfraMessageRole.ASSISTANT,
        generation_request={"model": "provider/model", "provider_request_options": expected},
    )

    result = _make_repo()._convert_message_to_domain_entity(infra_msg)

    assert result.generation_request is not None
    assert result.generation_request.provider_request_options == ProviderRequestOptions.model_validate(expected)


def test_convert_message_reads_selected_history_count_from_generation_snapshot() -> None:
    saved_message_id = uuid.uuid4()
    infra_msg = _base_infra_message(
        role=InfraMessageRole.ASSISTANT,
        generation_request={
            "context_selection": {
                "message_ids": [str(saved_message_id)],
                "selected_message_count": 2,
            }
        },
    )

    result = _make_repo()._convert_message_to_domain_entity(infra_msg)

    assert result.generation_request is not None
    assert result.generation_request.context_selection is not None
    assert result.generation_request.context_selection.message_ids == [saved_message_id]
    assert result.generation_request.context_selection.selected_message_count == 2


# ---------------------------------------------------------------------------
# generation_telemetry round-trip
# ---------------------------------------------------------------------------


class TestGenerationTelemetryRoundTrip:
    def test_part_telemetry_is_preserved_through_serialization(self) -> None:
        """part_telemetry serialized via model_dump then deserialized via _convert retains values."""
        answer_part_id = uuid.uuid4()
        reasoning_part_id = uuid.uuid4()

        telemetry = GenerationTelemetry(
            started_at=datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC),
            completed_at=datetime(2026, 1, 1, 0, 0, 5, tzinfo=UTC),
            time_to_first_token_ms=120,
            part_telemetry={
                str(answer_part_id): PartTelemetry(
                    source="answer",
                    generated_started_at=datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC),
                    generated_completed_at=datetime(2026, 1, 1, 0, 0, 5, tzinfo=UTC),
                ),
                str(reasoning_part_id): PartTelemetry(
                    source="reasoning",
                    generated_started_at=datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC),
                    generated_completed_at=datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC),
                ),
            },
        )
        serialized = telemetry.model_dump(mode="json", exclude_none=True)

        repo = _make_repo()
        infra_msg = _base_infra_message(
            role=InfraMessageRole.ASSISTANT,
            parts=[
                {"type": "reasoning", "thinking": "step", "id": str(reasoning_part_id)},
                {"type": "text", "text": "answer", "id": str(answer_part_id)},
            ],
            generation_telemetry=serialized,
        )
        result = repo._convert_message_to_domain_entity(infra_msg)

        assert result.generation_telemetry is not None
        assert result.generation_telemetry.time_to_first_token_ms == 120
        assert result.generation_telemetry.part_telemetry is not None
        answer_pt = result.generation_telemetry.part_telemetry[str(answer_part_id)]
        assert answer_pt.source == "answer"
        assert answer_pt.generated_completed_at == datetime(2026, 1, 1, 0, 0, 5, tzinfo=UTC)
        reasoning_pt = result.generation_telemetry.part_telemetry[str(reasoning_part_id)]
        assert reasoning_pt.source == "reasoning"

    def test_transition_telemetry_is_preserved_through_serialization(self) -> None:
        """transition_telemetry serialized via model_dump then deserialized via _convert retains kind and at."""
        answer_part_id = uuid.uuid4()
        switch_at = datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC)

        from filomesa.domain.value_objects.generation_record import PartTransitionTelemetry

        telemetry = GenerationTelemetry(
            transition_telemetry=[
                PartTransitionTelemetry(
                    kind=PartTransitionKind.REASONING_TO_ANSWER,
                    to_part_id=answer_part_id,
                    at=switch_at,
                )
            ],
        )
        serialized = telemetry.model_dump(mode="json", exclude_none=True)

        repo = _make_repo()
        infra_msg = _base_infra_message(
            role=InfraMessageRole.ASSISTANT,
            parts=[{"type": "text", "text": "ans", "id": str(answer_part_id)}],
            generation_telemetry=serialized,
        )
        result = repo._convert_message_to_domain_entity(infra_msg)

        assert result.generation_telemetry is not None
        assert result.generation_telemetry.transition_telemetry is not None
        transition = result.generation_telemetry.transition_telemetry[0]
        assert transition.kind == PartTransitionKind.REASONING_TO_ANSWER
        assert transition.at == switch_at
        assert transition.to_part_id == answer_part_id

    def test_unknown_part_telemetry_reference_is_rejected(self) -> None:
        """part_telemetry keyed to a UUID not present in parts raises AppException."""
        existing_part_id = uuid.uuid4()
        unknown_part_id = uuid.uuid4()

        telemetry = GenerationTelemetry(
            part_telemetry={
                str(unknown_part_id): PartTelemetry(source="answer"),
            },
        )
        serialized = telemetry.model_dump(mode="json", exclude_none=True)

        repo = _make_repo()
        infra_msg = _base_infra_message(
            role=InfraMessageRole.ASSISTANT,
            parts=[{"type": "text", "text": "answer", "id": str(existing_part_id)}],
            generation_telemetry=serialized,
        )
        with pytest.raises(AppException, match="part_telemetry references an unknown part id"):
            repo._convert_message_to_domain_entity(infra_msg)


@pytest.mark.parametrize(
    ("stored", "expected"),
    [
        ("stop", FinishReason.STOP),
        ("length", FinishReason.LENGTH),
        ("content_filter", FinishReason.CONTENT_FILTER),
        ("aborted", FinishReason.ABORTED),
        ("something_new", FinishReason.OTHER),
        ("", None),
        (None, None),
    ],
)
def test_convert_message_reads_stored_finish_reason_as_closed_vocabulary(
    stored: str | None, expected: FinishReason | None
) -> None:
    """Persisted JSONB values outside the vocabulary are read as ``other`` without rewriting the row."""
    repo = _make_repo()
    stored_json: dict[str, object] = {"finish_reason": stored, "token_usage": {"total_tokens": 3}}
    infra_msg = _base_infra_message(generation_result=stored_json)

    result = repo._convert_message_to_domain_entity(infra_msg)

    assert result.generation_result is not None
    assert result.generation_result.finish_reason == expected
    assert result.generation_result.token_usage is not None
    assert result.generation_result.token_usage.total_tokens == 3
    assert stored_json == {"finish_reason": stored, "token_usage": {"total_tokens": 3}}
    assert infra_msg.generation_result == {"finish_reason": stored, "token_usage": {"total_tokens": 3}}


@pytest.mark.parametrize("stored", [None, {}])
def test_convert_message_treats_absent_generation_result_as_none(stored: object) -> None:
    repo = _make_repo()
    infra_msg = _base_infra_message(generation_result=stored)

    result = repo._convert_message_to_domain_entity(infra_msg)

    assert result.generation_result is None


def test_convert_keeps_a_persisted_failure() -> None:
    infra_msg = _base_infra_message(
        role=InfraMessageRole.ASSISTANT,
        generation_result={
            "failure": {
                "source": "server_observed",
                "error_id": "0191d3a4-0000-7000-8000-000000000001",
                "error_code": "error.externalApi.openaiError",
                "phase": "provider_eof",
            }
        },
    )

    result = _make_repo()._convert_message_to_domain_entity(infra_msg)

    assert result.generation_result is not None
    assert result.generation_result.failure == GenerationFailure(
        source=GenerationFailureSource.SERVER_OBSERVED,
        error_id=uuid.UUID("0191d3a4-0000-7000-8000-000000000001"),
        error_code=ExternalApiErrorCode.OPENAI_ERROR,
        phase=StreamFailurePhase.PROVIDER_EOF,
    )


def test_convert_keeps_the_failure_when_its_vocabulary_has_moved_on() -> None:
    infra_msg = _base_infra_message(
        role=InfraMessageRole.ASSISTANT,
        generation_result={
            "failure": {"source": "server_observed", "error_code": "error.removed.code", "phase": "removed-phase"}
        },
    )

    result = _make_repo()._convert_message_to_domain_entity(infra_msg)

    assert result.generation_result is not None
    assert result.generation_result.failure == GenerationFailure(source=GenerationFailureSource.SERVER_OBSERVED)
