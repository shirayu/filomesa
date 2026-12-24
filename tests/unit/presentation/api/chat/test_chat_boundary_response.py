"""Characterization tests for chat message API response boundaries."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.content_part import (
    ContentPartType,
    ImagePart,
    ImageQualityHint,
    ReasoningPart,
    TextPart,
)
from filomesa.domain.value_objects.generation_record import (
    FinishReason,
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
    PartTelemetry,
)
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.mappers import build_chat_message_response


@pytest.mark.asyncio
async def test_chat_message_response_preserves_canonical_parts_and_adds_image_representation_urls() -> None:
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    message_id = uuid.uuid4()
    reasoning_part_id = uuid.uuid4()
    text_part_id = uuid.uuid4()
    image_part_id = uuid.uuid4()
    media_asset_id = uuid.uuid4()

    message = ChatMessage(
        id=message_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        parts=[
            ReasoningPart(id=reasoning_part_id, type=ContentPartType.REASONING, thinking="plan"),
            TextPart(id=text_part_id, type=ContentPartType.TEXT, text="answer"),
            ImagePart(
                id=image_part_id,
                type=ContentPartType.IMAGE,
                media_type="image/png",
                media_asset_id=media_asset_id,
                quality_hint=ImageQualityHint.HIGH,
            ),
        ],
        parent_chat_message_id=None,
        created_at=datetime(2026, 7, 6, tzinfo=UTC),
        generation_request=GenerationRequestSnapshot(model="openai/gpt-4o"),
        generation_result=GenerationResult(finish_reason=FinishReason.STOP),
        generation_telemetry=GenerationTelemetry(
            time_to_first_token_ms=42,
            part_telemetry={str(text_part_id): PartTelemetry(source="answer")},
        ),
    )

    response = await build_chat_message_response(
        message,
        {media_asset_id: MediaAssetPartMetadata(filename=None, original_size_bytes=1024)},
    )
    payload = response.model_dump(mode="json")

    assert payload["id"] == str(message_id)
    assert payload["parts"][0] == {"id": str(reasoning_part_id), "type": "reasoning", "thinking": "plan"}
    assert payload["parts"][1] == {"id": str(text_part_id), "type": "text", "text": "answer"}
    assert payload["parts"][2] == {
        "id": str(image_part_id),
        "type": "image",
        "media_type": "image/png",
        "media_asset_id": str(media_asset_id),
        "filename": None,
        "quality_hint": "high",
        "original_size_bytes": 1024,
        "display_url": f"/api/media/assets/{media_asset_id}/content?representation=display",
        "full_url": f"/api/media/assets/{media_asset_id}/content?representation=full",
        "download_url": f"/api/media/assets/{media_asset_id}/content?representation=download",
        "export_relative_path": None,
    }
    assert payload["generation_request"] == {
        "model": "openai/gpt-4o",
        "chat_params": None,
        "chat_prompt_config": None,
        "provider_request_options": None,
        "context_selection": None,
        "prompt_length": None,
        "prefix_length": None,
    }
    assert payload["generation_result"] == {"finish_reason": "stop", "token_usage": None, "failure": None}
    assert payload["generation_telemetry"] == {
        "started_at": None,
        "completed_at": None,
        "time_to_first_token_ms": 42,
        "part_telemetry": {
            str(text_part_id): {
                "source": "answer",
                "generated_started_at": None,
                "generated_completed_at": None,
                "metadata": None,
            }
        },
        "transition_telemetry": None,
    }
