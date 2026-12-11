"""Media asset resolution tests for ChatCompletionUseCase (sessionless image/audio requests)."""

import uuid
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.media_asset import MediaAsset
from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_request import ChatCompletionParameters
from filomesa.domain.value_objects.media_asset import MediaPurpose, MediaVariantKind
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_message import ProviderAudioPart, ProviderImagePart
from filomesa.usecase.chat.chat_completion import (
    ChatCompletionUseCase,
    ChatCompletionUseCaseRequest,
)
from tests.unit.stubs.domain_services import StubChatService
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestChatCompletionMediaResolution:
    """Test image/audio asset resolution and owner validation."""

    @pytest.mark.asyncio
    async def test_resolves_media_asset_before_provider_service_conversion(
        self,
        chat_domain_service: Any,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ) -> None:
        """Asset variants must survive the ProviderRequestMessage conversion boundary."""
        user_id = uuid.uuid4()
        asset_id = uuid.uuid4()
        storage_key = MediaObjectKey.parse(f"media/{user_id}/{asset_id}/original.jpg")
        uow = StubUnitOfWork()
        uow.media_asset.assets[asset_id] = MediaAsset.model_construct(
            owner_user_id=user_id,
            purpose=MediaPurpose.VISION,
            variants=[
                SimpleNamespace(
                    kind=MediaVariantKind.ORIGINAL,
                    storage_key=storage_key,
                    content_type="image/jpeg",
                )
            ],
        )
        storage = AsyncMock(spec=MediaStorageInterface)
        storage.get.return_value = b"image"
        use_case = ChatCompletionUseCase(chat_domain_service=chat_domain_service, uow=uow, storage=storage)
        chat_service_stub.set_completion_response(sample_completion)
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse("gpt-4"),
            completion_params=ChatCompletionParameters(
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "look at this"},
                            {"type": "image_url", "image_url": {"url": str(asset_id)}},
                        ],
                    }
                ],
            ),
            user_id=user_id,
        )

        await use_case.execute(request)

        args, _ = chat_service_stub.complete_chat_calls.get_last_call_args()
        parts = args[0].messages[0].parts
        assert len(parts) == 2
        assert parts[1] == ProviderImagePart(data=b"image", content_type="image/jpeg")

    @pytest.mark.asyncio
    async def test_resolves_audio_asset_before_provider_service_conversion(
        self,
        chat_domain_service: Any,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ) -> None:
        """Sessionless first-turn audio must survive to the provider service boundary as a resolved DOWNLOAD variant."""
        user_id = uuid.uuid4()
        asset_id = uuid.uuid4()
        storage_key = MediaObjectKey.parse(f"media/{user_id}/{asset_id}/original.wav")
        uow = StubUnitOfWork()
        uow.media_asset.assets[asset_id] = MediaAsset.model_construct(
            owner_user_id=user_id,
            purpose=MediaPurpose.AUDIO,
            variants=[
                SimpleNamespace(
                    kind=MediaVariantKind.ORIGINAL,
                    storage_key=storage_key,
                    content_type="audio/wav",
                )
            ],
        )
        storage = AsyncMock(spec=MediaStorageInterface)
        storage.get.return_value = b"independent-audio-fixture-bytes"
        use_case = ChatCompletionUseCase(chat_domain_service=chat_domain_service, uow=uow, storage=storage)
        chat_service_stub.set_completion_response(sample_completion)
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse("gpt-4"),
            completion_params=ChatCompletionParameters(
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "transcribe this"},
                            {
                                "type": "input_audio",
                                "input_audio": {"data": str(asset_id), "format": "wav"},
                            },
                        ],
                    }
                ],
            ),
            user_id=user_id,
        )

        await use_case.execute(request)

        args, _ = chat_service_stub.complete_chat_calls.get_last_call_args()
        parts = args[0].messages[0].parts
        assert len(parts) == 2
        assert parts[1] == ProviderAudioPart(data=b"independent-audio-fixture-bytes", content_type="audio/wav")

    @pytest.mark.asyncio
    async def test_audio_completion_rejects_missing_or_foreign_asset(
        self,
        chat_domain_service: Any,
    ) -> None:
        """Unknown or foreign-owned audio assets must be rejected before invoking the provider."""
        asset_id = uuid.uuid4()
        use_case = ChatCompletionUseCase(
            chat_domain_service=chat_domain_service,
            uow=StubUnitOfWork(),
            storage=AsyncMock(spec=MediaStorageInterface),
        )
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse("gpt-4"),
            completion_params=ChatCompletionParameters(
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_audio", "input_audio": {"data": str(asset_id), "format": "wav"}},
                        ],
                    }
                ],
            ),
            user_id=uuid.uuid4(),
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_image_completion_requires_media_repository(
        self,
        chat_domain_service: Any,
    ) -> None:
        """Authenticated image completion must not bypass asset resolution."""
        asset_id = uuid.uuid4()
        use_case = ChatCompletionUseCase(chat_domain_service=chat_domain_service)
        request = self._image_completion_request(asset_id, uuid.uuid4())

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ServerErrorCode.CONFIGURATION_ERROR

    @pytest.mark.asyncio
    async def test_image_completion_rejects_missing_or_foreign_asset(
        self,
        chat_domain_service: Any,
    ) -> None:
        """Unknown assets must be rejected before invoking the provider."""
        use_case = ChatCompletionUseCase(
            chat_domain_service=chat_domain_service,
            uow=StubUnitOfWork(),
            storage=AsyncMock(spec=MediaStorageInterface),
        )
        request = self._image_completion_request(uuid.uuid4(), uuid.uuid4())

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    @staticmethod
    def _image_completion_request(asset_id: uuid.UUID, user_id: uuid.UUID) -> ChatCompletionUseCaseRequest:
        return ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse("gpt-4"),
            completion_params=ChatCompletionParameters(
                messages=[
                    {
                        "role": "user",
                        "content": [{"type": "image_url", "image_url": {"url": str(asset_id)}}],
                    }
                ],
            ),
            user_id=user_id,
        )
