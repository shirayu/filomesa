"""Regression coverage for the persisted chat image attachment limit."""

import uuid

import pytest

from filomesa.domain.value_objects.content_part import ContentPartType
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.schemas.requests.chat import SaveChatMessageRequest, SaveImagePartRequest


def _image_part(index: int) -> SaveImagePartRequest:
    return SaveImagePartRequest(
        type=ContentPartType.IMAGE,
        media_type="image/jpeg",
        media_asset_id=uuid.UUID(int=index),
    )


def test_chat_accepts_five_image_parts() -> None:
    request = SaveChatMessageRequest(
        role=MessageRole.USER,
        parts=[_image_part(index) for index in range(1, 6)],
    )

    assert len(request.parts) == 5


def test_chat_rejects_six_image_parts_with_the_existing_limit_message() -> None:
    with pytest.raises(ValueError, match="Maximum of 5 image attachments exceeded per message"):
        SaveChatMessageRequest(
            role=MessageRole.USER,
            parts=[_image_part(index) for index in range(1, 7)],
        )
