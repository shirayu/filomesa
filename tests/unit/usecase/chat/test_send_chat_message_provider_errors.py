"""Tests for SendChatMessageUseCase provider error propagation."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.media_asset import MediaAsset
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart
from filomesa.domain.value_objects.media_asset import MediaPurpose, MediaVariantKind
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.conftest import make_session as _make_session

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


@pytest.mark.asyncio
async def test_provider_iterator_error_is_not_reclassified_by_the_use_case() -> None:
    """Provider iterator failures are preserved for the adapter or stream lifecycle owner."""
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    media_asset_id = uuid.uuid4()
    part = ImagePart(
        id=uuid.uuid4(), type=ContentPartType.IMAGE, media_type="image/jpeg", media_asset_id=media_asset_id
    )
    msg = ChatMessage(role=MessageRole.USER, parts=[part])

    usecase, uow = _build_rejecting_usecase()
    uow.media_asset.assets[media_asset_id] = MediaAsset.model_construct(
        owner_user_id=user_id,
        purpose=MediaPurpose.VISION,
        variants=[
            SimpleNamespace(
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey.parse(f"media/{user_id}/{media_asset_id}/original.jpg"),
                content_type="image/jpeg",
            )
        ],
    )
    await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            message=msg,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/text-only-model"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )

    with pytest.raises(RuntimeError) as exc_info:
        async for _ in response.completion:
            pass

    assert isinstance(exc_info.value, RuntimeError)
    assert str(exc_info.value) == "image input is not supported by this model"


def _build_rejecting_usecase() -> tuple[SendChatMessageUseCase, StubUnitOfWork]:
    storage = AsyncMock(spec=MediaStorageInterface)
    storage.get.return_value = b"x" * 100
    storage.move.return_value = None

    provider = MagicMock(spec=LLMProviderInterface)

    async def rejecting_stream(*a: Any, **kw: Any):
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("unreachable")
        raise RuntimeError("image input is not supported by this model")

    provider.stream_chat_from_messages.side_effect = rejecting_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider
    uow = StubUnitOfWork()
    return (
        SendChatMessageUseCase(
            uow=uow,
            storage=storage,
            provider_registry=registry,
            media_settings=MediaSettings(),
            abort_persist_timeout_seconds=5,
        ),
        uow,
    )
