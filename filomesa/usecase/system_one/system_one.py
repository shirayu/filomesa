from filomesa.domain.errors.codes import ProviderErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.llm_provider import SystemOneCapability
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId, WireModelId
from filomesa.domain.value_objects.json_types import JsonValue
from filomesa.domain.value_objects.media_constraints import IMAGE_MAX_PER_MESSAGE
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.domain.value_objects.provider_message import ProviderImagePart
from filomesa.domain.value_objects.system_one import (
    SystemOneAnswer,
    SystemOneQuestion,
    SystemOneQuestionId,
    SystemOneUsage,
    serialize_system_one_state,
)
from filomesa.domain.value_objects.system_one_provider import SystemOneProviderRequest
from filomesa.usecase.chat.list_models import ListModelsUseCase, ListModelsUseCaseRequest
from filomesa.usecase.chat.provider_message_conversion import ProviderMediaResolver
from filomesa.usecase.chat.provider_resolution import validated_model_identifier
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.system_one.response_validation import validate_system_one_response


class SystemOneUseCaseRequest(UseCaseRequest):
    user_id: UserId
    model_identifier: ModelIdentifier
    state: JsonValue
    questions: dict[SystemOneQuestionId, SystemOneQuestion]
    image_asset_ids: list[MediaAssetId]


class SystemOneUseCaseResponse(UseCaseResponse):
    model: WireModelId
    answers: dict[SystemOneQuestionId, SystemOneAnswer]
    usage: SystemOneUsage


class SystemOneUseCase(BaseUseCase[SystemOneUseCaseRequest, SystemOneUseCaseResponse]):
    """Stateless typed-decision call; nothing is persisted and nothing is streamed."""

    def __init__(
        self,
        provider_registry: ProviderRegistryInterface,
        list_models: ListModelsUseCase,
        uow: UnitOfWorkInterface,
        storage: MediaStorageInterface,
    ) -> None:
        self._provider_registry = provider_registry
        self._list_models = list_models
        self._uow = uow
        self._storage = storage

    async def execute(self, request: SystemOneUseCaseRequest) -> SystemOneUseCaseResponse:
        state_text = serialize_system_one_state(request.state)
        identifier = validated_model_identifier(
            await self._provider_registry.resolve_identifier_async(request.model_identifier)
        )
        if identifier is None:
            raise AppException(ProviderErrorCode.MODEL_NOT_FOUND, "Model not found")
        wire_model_id = identifier.to_wire_value()
        capabilities = await self._model_capabilities(request.user_id, wire_model_id)
        if capabilities.decision_output is not CapabilitySupport.SUPPORTED:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"Model '{wire_model_id}' is not a decision model and cannot answer System One requests.",
            )
        if request.image_asset_ids and capabilities.image_input is not CapabilitySupport.SUPPORTED:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"Model '{wire_model_id}' does not support image inputs.",
            )
        if len(request.image_asset_ids) > IMAGE_MAX_PER_MESSAGE:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID, f"At most {IMAGE_MAX_PER_MESSAGE} images are allowed."
            )

        provider = await self._provider_registry.resolve_async(identifier)
        if not isinstance(provider, SystemOneCapability):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"The provider of model '{wire_model_id}' does not support System One requests.",
            )
        images = await self._resolve_images(request.user_id, request.image_asset_ids)
        response = await provider.complete_system_one(
            SystemOneProviderRequest(
                model=identifier.provider_model_id,
                state=state_text,
                questions=request.questions,
                images=images,
            )
        )
        validate_system_one_response(request.questions, response)
        return SystemOneUseCaseResponse(model=wire_model_id, answers=response.answers, usage=response.usage)

    async def _model_capabilities(self, user_id: UserId, wire_model_id: WireModelId) -> ModelCapabilities:
        listing = await self._list_models.execute(ListModelsUseCaseRequest(user_id=user_id))
        for model in listing.models:
            if model.id == wire_model_id:
                capabilities = getattr(model, "capabilities", None)
                return capabilities if isinstance(capabilities, ModelCapabilities) else ModelCapabilities()
        raise AppException(ProviderErrorCode.MODEL_NOT_FOUND, f"Model '{wire_model_id}' not found")

    async def _resolve_images(self, user_id: UserId, asset_ids: list[MediaAssetId]) -> list[ProviderImagePart]:
        if not asset_ids:
            return []
        async with self._uow:
            resolver = ProviderMediaResolver(self._uow, self._storage, user_id)
            return await resolver.resolve_image_assets(asset_ids)
