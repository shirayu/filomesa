"""Schema-level validation tests for chat message requests."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.schemas.requests.chat import (
    CreateChatSessionRequest,
    SaveChatMessageRequest,
    SaveContentPartRequest,
    SaveImagePartRequest,
)


def make_chat_request(messages_parts: list[list[dict[str, Any]]]) -> CreateChatSessionRequest:
    messages: list[SaveChatMessageRequest] = []
    for parts in messages_parts:
        parsed_parts: list[SaveContentPartRequest] = []
        for part in parts:
            if part["type"] == "image":
                parsed_parts.append(
                    SaveImagePartRequest(
                        type=ContentPartType.IMAGE,
                        media_type=part["media_type"],
                        media_asset_id=part["media_asset_id"],
                    )
                )
            elif part["type"] == "text":
                parsed_parts.append(
                    TextPart(
                        type=ContentPartType.TEXT,
                        text=part["text"],
                    )
                )
        messages.append(
            SaveChatMessageRequest(
                role=MessageRole.USER,
                parts=parsed_parts,
            )
        )
    return CreateChatSessionRequest(session_title="Test session", messages=messages)


def test_media_attachment_count_limit() -> None:
    parts_5: list[dict[str, Any]] = []
    for _ in range(5):
        parts_5.append(
            {
                "type": "image",
                "media_type": "image/jpeg",
                "media_asset_id": uuid.uuid4(),
            }
        )

    make_chat_request([parts_5])

    parts_6: list[dict[str, Any]] = []
    for _ in range(6):
        parts_6.append(
            {
                "type": "image",
                "media_type": "image/jpeg",
                "media_asset_id": uuid.uuid4(),
            }
        )

    with pytest.raises(ValidationError):
        make_chat_request([parts_6])
