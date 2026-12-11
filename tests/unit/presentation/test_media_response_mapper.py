"""Tests for media_response_mapper."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.media_response_mapper import build_media_references_response
from filomesa.usecase.media.get_media_references import GetMediaReferencesUseCaseResponse, MediaReferenceItem


def test_build_media_references_response_maps_items() -> None:
    session_id = uuid4()
    message_id = uuid4()
    created_at = datetime.now(UTC)
    result = GetMediaReferencesUseCaseResponse(
        items=(
            MediaReferenceItem(
                session_id=session_id,
                session_title="My Session",
                message_id=message_id,
                message_role=MessageRole.USER,
                created_at=created_at,
            ),
        )
    )

    response = build_media_references_response(result)

    assert len(response.items) == 1
    item = response.items[0]
    assert item.session_id == session_id
    assert item.session_title == "My Session"
    assert item.message_id == message_id
    assert item.message_role == MessageRole.USER
    assert item.created_at == created_at


def test_build_media_references_response_empty() -> None:
    response = build_media_references_response(GetMediaReferencesUseCaseResponse(items=()))

    assert response.items == []
