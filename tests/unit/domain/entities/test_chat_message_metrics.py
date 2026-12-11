"""Tests for ChatMessage generation record fields (request / result / telemetry).

Derived metrics (generation_duration_ms, tokens_per_second) are not entity
properties. They are computed at the selector / payload-builder level. These
tests assert the canonical storage shape instead.
"""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.generation_record import (
    FinishReason,
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
    TokenUsage,
)
from filomesa.domain.value_objects.message_role import MessageRole


class TestChatMessageMetrics:
    @pytest.fixture
    def sample_user_id(self) -> uuid.UUID:
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def sample_session_id(self) -> uuid.UUID:
        return uuid.UUID("00000000-0000-0000-0000-000000000002")

    class TestGenerationRecordFields:
        def test_telemetry_stores_timestamps(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            start = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
            end = datetime(2025, 1, 1, 12, 0, 2, 500000, tzinfo=UTC)
            message = ChatMessage(
                role=MessageRole.ASSISTANT,
                parts=[TextPart(type=ContentPartType.TEXT, text="Response")],
                user_id=sample_user_id,
                session_id=sample_session_id,
                generation_telemetry=GenerationTelemetry(started_at=start, completed_at=end),
            )
            assert message.generation_telemetry is not None
            assert message.generation_telemetry.started_at == start
            assert message.generation_telemetry.completed_at == end

        def test_result_stores_token_usage(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = ChatMessage(
                role=MessageRole.ASSISTANT,
                parts=[TextPart(type=ContentPartType.TEXT, text="Response")],
                user_id=sample_user_id,
                session_id=sample_session_id,
                generation_result=GenerationResult(
                    finish_reason=FinishReason.STOP,
                    token_usage=TokenUsage(prompt_tokens=50, completion_tokens=100, total_tokens=150),
                ),
            )
            assert message.generation_result is not None
            assert message.generation_result.finish_reason == "stop"
            assert message.generation_result.token_usage is not None
            assert message.generation_result.token_usage.total_tokens == 150
            assert message.get_tokens_used() == 150

        def test_message_with_all_generation_record_fields(
            self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID
        ) -> None:
            start = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
            end = datetime(2025, 1, 1, 12, 0, 3, tzinfo=UTC)
            message = ChatMessage(
                role=MessageRole.ASSISTANT,
                parts=[TextPart(type=ContentPartType.TEXT, text="Complete response with metrics")],
                user_id=sample_user_id,
                session_id=sample_session_id,
                generation_request=GenerationRequestSnapshot(model="gpt-4", prompt_length=250),
                generation_result=GenerationResult(
                    finish_reason=FinishReason.STOP,
                    token_usage=TokenUsage(prompt_tokens=50, completion_tokens=100, total_tokens=150),
                ),
                generation_telemetry=GenerationTelemetry(
                    started_at=start,
                    completed_at=end,
                    time_to_first_token_ms=200,
                ),
            )

            assert message.get_model() == "gpt-4"
            assert message.generation_request is not None
            assert message.generation_request.prompt_length == 250
            assert message.generation_result is not None
            assert message.generation_result.token_usage is not None
            assert message.generation_result.token_usage.prompt_tokens == 50
            assert message.generation_result.token_usage.completion_tokens == 100
            assert message.generation_telemetry is not None
            assert message.generation_telemetry.time_to_first_token_ms == 200
