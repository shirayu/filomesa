"""SystemOneUseCase boundary behavior: model gating, state text, image authorization, response validation."""

from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.codes import ProviderErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.json_types import JsonValue
from filomesa.domain.value_objects.media_asset import (
    AudioProperties,
    ImageProperties,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_constraints import IMAGE_MAX_PER_MESSAGE
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.model_availability import ModelAvailability
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.domain.value_objects.system_one import SystemOneNoulAnswer, SystemOneQuestionType, SystemOneUsage
from filomesa.domain.value_objects.system_one_provider import SystemOneProviderRequest, SystemOneProviderResponse
from filomesa.usecase.chat.list_models import ListModelsUseCase, ListModelsUseCaseResponse
from filomesa.usecase.system_one.system_one import SystemOneUseCase, SystemOneUseCaseRequest
from tests.fakes.media_storage import MediaStorageTestDouble
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_USER: UserId = UUID("00000000-0000-0000-0000-000000000001")
_QUESTIONS: dict[str, Any] = {"angry": {"type": "noul", "instructions": "Angry?"}}
_PNG = b"\x89PNG-bytes"


class _Provider:
    def __init__(self) -> None:
        self.requests: list[SystemOneProviderRequest] = []
        self.response = SystemOneProviderResponse(
            answers={"angry": SystemOneNoulAnswer(type=SystemOneQuestionType.NOUL, noul=0.6)},
            usage=SystemOneUsage(input_tokens=7, output_tokens=0),
        )

    async def complete_system_one(self, request: SystemOneProviderRequest) -> SystemOneProviderResponse:
        self.requests.append(request)
        return self.response


class _Registry:
    def __init__(self, provider: object, *, resolves: bool = True) -> None:
        self._provider = provider
        self._resolves = resolves

    async def resolve_identifier_async(self, identifier: ModelIdentifier) -> ModelIdentifier | None:
        if not self._resolves:
            return None
        return ModelIdentifier.from_provider_model_id("llama", identifier.provider_model_id)

    async def resolve_async(self, identifier: ModelIdentifier) -> object:
        return self._provider


class _Storage(MediaStorageTestDouble):
    def __init__(self) -> None:
        self.reads: list[MediaObjectKey] = []

    async def get(self, key: MediaObjectKey) -> bytes:
        self.reads.append(key)
        return _PNG


def _model(model_id: str, **capabilities: CapabilitySupport) -> Model:
    model = Model(id=model_id, created=0, object="model", owned_by="llama")
    return model.model_copy(update={"capabilities": ModelCapabilities.model_validate(capabilities)})


def _asset(owner: UserId, purpose: MediaPurpose = MediaPurpose.VISION, size_bytes: int = 4) -> MediaAsset:
    properties: dict[str, Any] = (
        {"image_properties": ImageProperties(width=2, height=2)}
        if purpose is MediaPurpose.VISION
        else {"audio_properties": AudioProperties(duration_seconds=1.0)}
    )
    return MediaAsset(
        owner_user_id=owner,
        source=MediaSource.UPLOAD,
        purpose=purpose,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=purpose,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey(f"media/{owner}/{uuid4()}/original.png"),
                content_type="image/png" if purpose is MediaPurpose.VISION else "audio/wav",
                size_bytes=size_bytes,
                **properties,
            )
        ],
    )


class _Harness:
    def __init__(self, models: list[Model], *, provider: object | None = None, resolves: bool = True) -> None:
        self.provider = _Provider()
        self.uow = StubUnitOfWork()
        self.storage = _Storage()
        list_models = AsyncMock(spec=ListModelsUseCase)
        list_models.execute.return_value = ListModelsUseCaseResponse(
            models=models, availability=ModelAvailability.AVAILABLE
        )
        self.usecase = SystemOneUseCase(
            _Registry(self.provider if provider is None else provider, resolves=resolves),  # pyright: ignore[reportArgumentType]  # minimal registry fake
            list_models,
            self.uow,
            self.storage,
        )

    async def add_asset(self, asset: MediaAsset) -> MediaAssetId:
        await self.uow.media_asset_command.create(asset)
        return asset.id

    async def run(
        self, *, state: JsonValue = "hello", images: list[MediaAssetId] | None = None, model: str = "decider"
    ) -> Any:
        return await self.usecase.execute(
            SystemOneUseCaseRequest.model_validate(
                {
                    "user_id": _USER,
                    "model_identifier": ModelIdentifier.parse(model),
                    "state": state,
                    "questions": _QUESTIONS,
                    "image_asset_ids": images or [],
                }
            )
        )


_DECISION = {"decision_output": CapabilitySupport.SUPPORTED}
_DECISION_VISION = {**_DECISION, "image_input": CapabilitySupport.SUPPORTED}


async def _expect_field_invalid(harness: _Harness, **kwargs: Any) -> AppException:
    with pytest.raises(AppException) as raised:
        await harness.run(**kwargs)
    assert raised.value.error_code is ValidationErrorCode.FIELD_INVALID
    assert harness.provider.requests == []
    return raised.value


@pytest.mark.asyncio
async def test_returns_typed_answers_for_a_decision_model() -> None:
    harness = _Harness([_model("llama/decider", **_DECISION)])

    result = await harness.run()

    assert result.model == "llama/decider"
    assert result.answers["angry"].noul == 0.6
    assert result.usage.input_tokens == 7
    request = harness.provider.requests[0]
    assert (request.model, request.state, request.images) == ("decider", "hello", [])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ([{"role": "user", "content": "hi"}], '[{"content":"hi","role":"user"}]'),
        (
            {
                "messages": [
                    {
                        "role": "user",
                        "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}],
                    }
                ]
            },
            '{"messages":[{"content":[{"image_url":{"url":"data:image/png;base64,AAAA"},"type":"image_url"}],"role":"user"}]}',
        ),
        (
            {"input_audio": {"data": "AAAA", "format": "wav"}, "n": 1.5},
            '{"input_audio":{"data":"AAAA","format":"wav"},"n":1.5}',
        ),
        (None, "null"),
        (True, "true"),
        ("plain text", "plain text"),
    ],
)
async def test_json_state_is_forwarded_as_text_and_embedded_media_stays_inert(state: JsonValue, expected: str) -> None:
    harness = _Harness([_model("llama/decider", **_DECISION_VISION)])

    await harness.run(state=state)

    request = harness.provider.requests[0]
    assert request.state == expected
    assert request.images == []
    assert harness.storage.reads == []


@pytest.mark.asyncio
async def test_non_finite_state_is_rejected_before_the_provider() -> None:
    error = await _expect_field_invalid(_Harness([_model("llama/decider", **_DECISION)]), state=float("nan"))
    assert "finite JSON" in (error.message or "")


@pytest.mark.asyncio
@pytest.mark.parametrize("capabilities", [{}, {"decision_output": CapabilitySupport.UNSUPPORTED}])
async def test_non_decision_models_are_rejected_before_the_provider(capabilities: dict[str, CapabilitySupport]) -> None:
    error = await _expect_field_invalid(_Harness([_model("llama/decider", **capabilities)]))
    assert "not a decision model" in (error.message or "")


@pytest.mark.asyncio
async def test_unknown_model_is_reported_as_not_found() -> None:
    harness = _Harness([_model("llama/other", **_DECISION)])
    with pytest.raises(AppException) as raised:
        await harness.run()
    assert raised.value.error_code is ProviderErrorCode.MODEL_NOT_FOUND
    assert harness.provider.requests == []


@pytest.mark.asyncio
async def test_owner_scoped_image_assets_become_the_only_upstream_media() -> None:
    harness = _Harness([_model("llama/decider", **_DECISION_VISION)])
    first = await harness.add_asset(_asset(_USER))
    second = await harness.add_asset(_asset(_USER))

    await harness.run(images=[first, second])

    images = harness.provider.requests[0].images
    assert [(image.data, image.content_type) for image in images] == [(_PNG, "image/png")] * 2


@pytest.mark.asyncio
async def test_unresolvable_registry_identifier_is_reported_as_not_found() -> None:
    harness = _Harness([_model("llama/decider", **_DECISION)], resolves=False)
    with pytest.raises(AppException) as raised:
        await harness.run()
    assert raised.value.error_code is ProviderErrorCode.MODEL_NOT_FOUND
    assert harness.provider.requests == []


@pytest.mark.asyncio
async def test_more_than_the_per_message_image_limit_is_rejected_before_the_provider() -> None:
    harness = _Harness([_model("llama/decider", **_DECISION_VISION)])
    asset_ids = [await harness.add_asset(_asset(_USER)) for _ in range(IMAGE_MAX_PER_MESSAGE + 1)]
    error = await _expect_field_invalid(harness, images=asset_ids)
    assert "images are allowed" in (error.message or "")


@pytest.mark.asyncio
async def test_images_require_image_input_capability() -> None:
    harness = _Harness([_model("llama/decider", **_DECISION)])
    asset_id = await harness.add_asset(_asset(_USER))
    error = await _expect_field_invalid(harness, images=[asset_id])
    assert "image inputs" in (error.message or "")


@pytest.mark.asyncio
async def test_other_users_missing_and_wrong_kind_assets_are_rejected() -> None:
    harness = _Harness([_model("llama/decider", **_DECISION_VISION)])
    foreign = await harness.add_asset(_asset(uuid4()))
    audio = await harness.add_asset(_asset(_USER, MediaPurpose.AUDIO))
    quarantined = _asset(_USER)
    quarantined.state = MediaAssetState.QUARANTINED
    quarantined_id = await harness.add_asset(quarantined)

    for asset_id in (foreign, audio, quarantined_id, uuid4()):
        await _expect_field_invalid(harness, images=[asset_id])
    assert harness.storage.reads == []


@pytest.mark.asyncio
async def test_image_set_over_total_size_limit_is_rejected_before_reading_storage() -> None:
    harness = _Harness([_model("llama/decider", **_DECISION_VISION)])
    ids = [await harness.add_asset(_asset(_USER, size_bytes=6 * 1024 * 1024)) for _ in range(3)]

    error = await _expect_field_invalid(harness, images=ids)
    assert "total size" in (error.message or "")
    assert harness.storage.reads == []


@pytest.mark.asyncio
async def test_response_for_other_questions_is_an_upstream_error_and_returns_nothing() -> None:
    harness = _Harness([_model("llama/decider", **_DECISION)])
    harness.provider.response = SystemOneProviderResponse(
        answers={"other": SystemOneNoulAnswer(type=SystemOneQuestionType.NOUL, noul=0.6)},
        usage=SystemOneUsage(input_tokens=1, output_tokens=0),
    )

    with pytest.raises(AppException) as raised:
        await harness.run()
    assert raised.value.error_code is ProviderErrorCode.UPSTREAM_RESPONSE_INVALID


@pytest.mark.asyncio
async def test_provider_without_the_system_one_capability_is_rejected() -> None:
    harness = _Harness([_model("llama/decider", **_DECISION)], provider=object())

    with pytest.raises(AppException) as raised:
        await harness.run()
    assert raised.value.error_code is ValidationErrorCode.FIELD_INVALID
    assert "does not support System One" in (raised.value.message or "")
