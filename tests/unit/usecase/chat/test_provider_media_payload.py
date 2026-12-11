"""Provider media payload fixtures across the completion, send, continuation, and patch paths.

Expected payloads are fixed literals owned by this file. The separation regressions assert that
provider-bound media is never carried by the persisted ImagePart / InputAudioPart models.
"""

from __future__ import annotations

import base64
import uuid
from collections.abc import AsyncGenerator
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
from filomesa.domain.value_objects.chat_request import ChatCompletionParameters
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, InputAudioPart, TextPart
from filomesa.domain.value_objects.media_asset import MediaPurpose, MediaVariantKind
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.domain.value_objects.provider_request_patch_mode import ProviderRequestPatchMode
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.providers.openai_payload_builder import prepare_openai_api_messages
from filomesa.infrastructure.providers.request_builder import RequestPayloadBuilder
from filomesa.usecase.chat.chat_completion import ChatCompletionUseCase, ChatCompletionUseCaseRequest
from filomesa.usecase.chat.continue_assistant_message import (
    ContinueAssistantMessageUseCase,
    ContinueAssistantMessageUseCaseRequest,
)
from filomesa.usecase.chat.continue_assistant_message_contract import (
    ProviderRequestPatch,
    ProviderRequestPatchMessage,
)
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.domain_services import StubChatService
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.conftest import make_session as make_send_session
from tests.unit.usecase.chat.continue_assistant_message_helpers import (
    consume,
    seed_branch,
    stream_delta_factory,
    text_message,
)

_IMAGE_BYTES = b"fixture-image-bytes"
_AUDIO_BYTES = b"fixture-audio-bytes"
_IMAGE_URL = "data:image/png;base64," + base64.b64encode(_IMAGE_BYTES).decode()
_AUDIO_DATA = base64.b64encode(_AUDIO_BYTES).decode()
_PERSISTED_PART_TYPES = (ImagePart, InputAudioPart)


def _seed_asset(uow: StubUnitOfWork, user_id: uuid.UUID, purpose: MediaPurpose, content_type: str) -> uuid.UUID:
    asset_id = uuid.uuid4()
    uow.media_asset.assets[asset_id] = MediaAsset.model_construct(
        owner_user_id=user_id,
        purpose=purpose,
        variants=[
            SimpleNamespace(
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey.parse(f"media/{user_id}/{asset_id}/original"),
                content_type=content_type,
            )
        ],
    )
    return asset_id


def _assert_no_persisted_media(messages: list[Any]) -> None:
    for message in messages:
        parts = message.to_domain_parts() if hasattr(message, "to_domain_parts") else message.parts
        assert not any(isinstance(part, _PERSISTED_PART_TYPES) for part in parts)


@pytest.mark.asyncio
async def test_completion_path_payload_and_separation(
    chat_domain_service: Any, chat_service_stub: StubChatService, sample_completion: Any
) -> None:
    user_id = uuid.uuid4()
    uow = StubUnitOfWork()
    image_id = _seed_asset(uow, user_id, MediaPurpose.VISION, "image/png")
    audio_id = _seed_asset(uow, user_id, MediaPurpose.AUDIO, "audio/wav")
    storage = AsyncMock(spec=MediaStorageInterface)
    storage.get.side_effect = [_IMAGE_BYTES, _AUDIO_BYTES]
    chat_service_stub.set_completion_response(sample_completion)
    use_case = ChatCompletionUseCase(chat_domain_service=chat_domain_service, uow=uow, storage=storage)

    await use_case.execute(
        ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse("gpt-4"),
            completion_params=ChatCompletionParameters(
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "look"},
                            {"type": "image_url", "image_url": {"url": str(image_id)}},
                            {"type": "input_audio", "input_audio": {"data": str(audio_id), "format": "wav"}},
                        ],
                    }
                ],
            ),
            user_id=user_id,
        )
    )

    args, _ = chat_service_stub.complete_chat_calls.get_last_call_args()
    payload = RequestPayloadBuilder.build_api_payload(args[0])
    assert payload["messages"] == [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "look"},
                {"type": "image_url", "image_url": {"url": _IMAGE_URL}},
                {"type": "input_audio", "input_audio": {"data": _AUDIO_DATA, "format": "wav"}},
            ],
        }
    ]
    _assert_no_persisted_media(list(args[0].messages))


@pytest.mark.asyncio
async def test_send_path_payload_and_separation() -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    uow = StubUnitOfWork()
    image_id = _seed_asset(uow, user_id, MediaPurpose.VISION, "image/png")
    audio_id = _seed_asset(uow, user_id, MediaPurpose.AUDIO, "audio/wav")
    storage = AsyncMock(spec=MediaStorageInterface)
    storage.get.side_effect = [_IMAGE_BYTES, _AUDIO_BYTES]
    captured: list[Any] = []

    async def stream(messages: list[Any], *args: Any, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        captured.extend(messages)
        yield event_from_sse_fixture("chunk")

    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
    await uow.chat_session_command.create_session(make_send_session(session_id, user_id))
    user_message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[
            TextPart(type=ContentPartType.TEXT, text="look"),
            ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_id),
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO, media_type="audio/wav", media_asset_id=audio_id, format="wav"
            ),
        ],
        parent_chat_message_id=None,
    )

    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            message=user_message,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    async for _ in response.completion:
        pass

    assert prepare_openai_api_messages(captured) == [_expected_user_payload()]
    _assert_no_persisted_media(captured)


@pytest.mark.asyncio
async def test_continuation_path_payload_and_separation() -> None:
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    storage = AsyncMock(spec=MediaStorageInterface)
    storage.get.side_effect = [_IMAGE_BYTES, _AUDIO_BYTES]
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.resolve_async.return_value = provider
    usecase = ContinueAssistantMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    image_id = _seed_asset(uow, user_id, MediaPurpose.VISION, "image/png")
    audio_id = _seed_asset(uow, user_id, MediaPurpose.AUDIO, "audio/wav")
    parent_user = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="look",
        parent_id=None,
    )
    parent_user.parts.append(ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_id))
    parent_user.parts.append(
        InputAudioPart(type=ContentPartType.INPUT_AUDIO, media_type="audio/wav", media_asset_id=audio_id, format="wav")
    )
    source = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        text="Prefix",
        parent_id=parent_user.id,
    )
    await uow.chat_session_command.create_session(make_send_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, parent_user)
    await uow.chat_message_command.add_session_message(session_id, source)
    assert source.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source.id,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            capabilities=ModelCapabilities(
                image_input=CapabilitySupport.SUPPORTED, audio_input=CapabilitySupport.SUPPORTED
            ),
            chat_prompt_config=None,
        )
    )
    await consume(response.completion)

    messages = provider.stream_chat_from_messages.call_args.kwargs["messages"]
    assert prepare_openai_api_messages(messages)[0] == _expected_user_payload()
    _assert_no_persisted_media(messages)


@pytest.mark.asyncio
async def test_workflow_patch_path_resolves_media_without_persisted_parts() -> None:
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" generated")
    storage = AsyncMock(spec=MediaStorageInterface)
    storage.get.side_effect = [_IMAGE_BYTES, _AUDIO_BYTES]
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.resolve_async.return_value = provider
    usecase = ContinueAssistantMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source = await seed_branch(uow, session_id=session_id, user_id=user_id)
    image_id = _seed_asset(uow, user_id, MediaPurpose.VISION, "image/png")
    audio_id = _seed_asset(uow, user_id, MediaPurpose.AUDIO, "audio/wav")
    assert source.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source.id,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            capabilities=ModelCapabilities(
                image_input=CapabilitySupport.SUPPORTED, audio_input=CapabilitySupport.SUPPORTED
            ),
            provider_request_patch=ProviderRequestPatch(
                request_messages=[
                    ProviderRequestPatchMessage(
                        role=MessageRole.USER,
                        parts=[
                            TextPart(type=ContentPartType.TEXT, text="look"),
                            ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_id),
                            InputAudioPart(
                                type=ContentPartType.INPUT_AUDIO,
                                media_type="audio/wav",
                                media_asset_id=audio_id,
                                format="wav",
                            ),
                        ],
                    )
                ],
                request_messages_mode=ProviderRequestPatchMode.REPLACE,
            ),
            chat_prompt_config=None,
        )
    )
    await consume(response.completion)

    messages = provider.stream_chat_from_messages.call_args.kwargs["messages"]
    assert prepare_openai_api_messages(messages) == [_expected_user_payload()]
    _assert_no_persisted_media(messages)


def _expected_user_payload() -> dict[str, Any]:
    return {
        "role": "user",
        "content": [
            {"type": "text", "text": "look"},
            {"type": "image_url", "image_url": {"url": _IMAGE_URL}},
            {"type": "input_audio", "input_audio": {"data": _AUDIO_DATA, "format": "wav"}},
        ],
    }
