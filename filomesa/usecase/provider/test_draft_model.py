"""Use case for testing an unsaved provider draft without persistence."""

import asyncio

from pydantic import SecretStr, ValidationError

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.codes import ExternalApiErrorCode, ProviderErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.llm_provider import (
    LlamaSwapCompatibilityCapability,
    LLMProviderInterface,
    ProviderDraftModelTestCapability,
)
from filomesa.domain.services.llm_provider_factory import LLMProviderFactory
from filomesa.domain.value_objects.identifiers import DurationSeconds, ProviderId, ProviderModelId
from filomesa.domain.value_objects.llama_swap_version import (
    LlamaSwapCompatibility,
    LlamaSwapEligibilityReason,
    unknown_llama_swap_compatibility,
)
from filomesa.domain.value_objects.provider_draft_model_test import (
    ProviderDraftModelTestErrorCode,
    ProviderDraftModelTestOutcome,
    ProviderDraftModelTestResult,
    ProviderDraftModelTestStatus,
    ProviderDraftModelTestWarningCode,
)
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

_DRAFT_PROVIDER_ID = "draft-test-provider"
_DRAFT_PROVIDER_NAME = "Draft provider"


class ProviderDraftModelTestUseCaseRequest(UseCaseRequest):
    """Input contract for one in-memory provider configuration."""

    provider_type: str
    base_url: str
    api_key: SecretStr | None = None
    timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_TIMEOUT
    model_management_url: str | None = None
    stream_model_load_timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_STREAM_MODEL_LOAD_TIMEOUT
    provider_id: ProviderId | None = None


class ProviderDraftModelTestUseCaseResponse(UseCaseResponse):
    """Safe result for the presentation layer."""

    models: list[ProviderModelId]
    warnings: list[ProviderDraftModelTestWarningCode]
    model_test_status: ProviderDraftModelTestStatus = ProviderDraftModelTestStatus.SUCCESS
    model_test_error_code: ProviderDraftModelTestErrorCode | None = None
    llama_swap_compatibility: LlamaSwapCompatibility | None = None


_EXPECTED_MODEL_ERROR_CODES = frozenset(
    {
        ProviderErrorCode.DRAFT_TEST_TIMEOUT,
        ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE,
        ProviderErrorCode.DRAFT_TEST_MALFORMED_RESPONSE,
    }
)


class ProviderDraftModelTestUseCase(
    BaseUseCase[ProviderDraftModelTestUseCaseRequest, ProviderDraftModelTestUseCaseResponse]
):
    """Fetch draft models with an outer deadline and no command-side effects."""

    def __init__(
        self,
        unit_of_work: UnitOfWorkInterface,
        provider_factory: LLMProviderFactory,
    ) -> None:
        self._uow = unit_of_work
        self._provider_factory = provider_factory

    async def _resolve_api_key(self, request: ProviderDraftModelTestUseCaseRequest) -> str | None:
        if request.provider_id is None:
            return request.api_key.get_secret_value() if request.is_field_set("api_key") and request.api_key else None

        async with self._uow:
            existing = await self._uow.provider_config_query.get_by_id(request.provider_id)
            if existing is None:
                raise AppException(ProviderErrorCode.PROVIDER_NOT_FOUND, "Provider not found")
            if request.is_field_set("api_key"):
                return request.api_key.get_secret_value() if request.api_key else None
            return await self._uow.provider_config_query.get_api_key(request.provider_id)

    @staticmethod
    def _build_config(request: ProviderDraftModelTestUseCaseRequest) -> ProviderConfig:
        return ProviderConfig(
            id=request.provider_id or _DRAFT_PROVIDER_ID,
            name=_DRAFT_PROVIDER_NAME,
            provider_type=request.provider_type,
            base_url=request.base_url,
            timeout_seconds=request.timeout_seconds,
            model_management_url=request.model_management_url,
            stream_first_token_timeout_seconds=min(
                SystemConfigDefaults.LLM_PROVIDER_STREAM_FIRST_TOKEN_TIMEOUT,
                request.timeout_seconds,
            ),
            stream_inter_chunk_timeout_seconds=min(
                SystemConfigDefaults.LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT,
                request.timeout_seconds,
            ),
            stream_model_load_timeout_seconds=request.stream_model_load_timeout_seconds,
            is_active=True,
        )

    @staticmethod
    def _safe_exception(provider_code: ProviderErrorCode) -> AppException:
        messages = {
            ProviderErrorCode.DRAFT_TEST_TIMEOUT: "Provider draft model test timed out",
            ProviderErrorCode.DRAFT_TEST_UNSUPPORTED: "Provider draft model test is unsupported",
            ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE: "Provider draft model upstream is unavailable",
            ProviderErrorCode.DRAFT_TEST_MALFORMED_RESPONSE: "Provider draft model response was malformed",
        }
        return AppException(provider_code, messages[provider_code])

    @classmethod
    def _map_exception(cls, error: Exception) -> AppException:
        if isinstance(error, AppException):
            if error.error_code in {
                ProviderErrorCode.DRAFT_TEST_TIMEOUT,
                ProviderErrorCode.DRAFT_TEST_UNSUPPORTED,
                ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE,
                ProviderErrorCode.DRAFT_TEST_MALFORMED_RESPONSE,
                ProviderErrorCode.PROVIDER_NOT_FOUND,
            }:
                return error
            if error.error_code is ExternalApiErrorCode.OPENAI_TIMEOUT:
                return cls._safe_exception(ProviderErrorCode.DRAFT_TEST_TIMEOUT)
            if error.error_code is ServerErrorCode.CONFIGURATION_ERROR:
                return cls._safe_exception(ProviderErrorCode.DRAFT_TEST_UNSUPPORTED)
            return cls._safe_exception(ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE)
        if isinstance(error, (ValidationError, TypeError, ValueError, AttributeError)):
            return cls._safe_exception(ProviderErrorCode.DRAFT_TEST_MALFORMED_RESPONSE)
        return cls._safe_exception(ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE)

    async def _fetch_result(self, provider: LLMProviderInterface) -> ProviderDraftModelTestResult:
        if isinstance(provider, ProviderDraftModelTestCapability):
            return await provider.get_draft_model_test_result()
        models = await provider.get_available_models()
        return ProviderDraftModelTestResult(models=[model.id for model in models], warnings=[])

    @staticmethod
    def _compose(outcome: ProviderDraftModelTestOutcome) -> ProviderDraftModelTestUseCaseResponse:
        return ProviderDraftModelTestUseCaseResponse(**dict(outcome))

    async def _run_llama_swap_probes(
        self,
        provider: LLMProviderInterface,
        version_capability: LlamaSwapCompatibilityCapability,
        request: ProviderDraftModelTestUseCaseRequest,
    ) -> ProviderDraftModelTestUseCaseResponse:
        """Run the model and version probes independently under one shared deadline."""
        model_task = asyncio.create_task(self._fetch_result(provider))
        version_task = asyncio.create_task(version_capability.get_llama_swap_compatibility())
        tasks = (model_task, version_task)
        try:
            await asyncio.wait(tasks, timeout=request.timeout_seconds)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

        compatibility = self._version_outcome(version_task)
        if model_task.cancelled():
            return self._model_error(ProviderErrorCode.DRAFT_TEST_TIMEOUT, compatibility)
        model_error = model_task.exception()
        if model_error is None:
            result = model_task.result()
            return self._compose(
                ProviderDraftModelTestOutcome(
                    models=result.models,
                    warnings=result.warnings,
                    model_test_status=ProviderDraftModelTestStatus.SUCCESS,
                    llama_swap_compatibility=compatibility,
                )
            )
        if (
            isinstance(model_error, AppException)
            and isinstance(model_error.error_code, ProviderErrorCode)
            and model_error.error_code in _EXPECTED_MODEL_ERROR_CODES
        ):
            return self._model_error(model_error.error_code, compatibility)
        raise model_error

    @staticmethod
    def _version_outcome(task: asyncio.Task[LlamaSwapCompatibility]) -> LlamaSwapCompatibility:
        if task.cancelled():
            return unknown_llama_swap_compatibility(LlamaSwapEligibilityReason.VERSION_TIMEOUT)
        error = task.exception()
        if error is not None:
            raise error
        return task.result()

    def _model_error(
        self,
        code: ProviderErrorCode,
        compatibility: LlamaSwapCompatibility,
    ) -> ProviderDraftModelTestUseCaseResponse:
        return self._compose(
            ProviderDraftModelTestOutcome(
                models=[],
                warnings=[],
                model_test_status=ProviderDraftModelTestStatus.ERROR,
                model_test_error_code=ProviderDraftModelTestErrorCode(code.value),
                llama_swap_compatibility=compatibility,
            )
        )

    async def execute(
        self,
        request: ProviderDraftModelTestUseCaseRequest,
    ) -> ProviderDraftModelTestUseCaseResponse:
        try:
            try:
                ProviderType(request.provider_type)
            except ValueError:
                raise self._safe_exception(ProviderErrorCode.DRAFT_TEST_UNSUPPORTED) from None
            api_key = await self._resolve_api_key(request)
            config = self._build_config(request)
            provider = self._provider_factory(config, api_key)
            if isinstance(provider, LlamaSwapCompatibilityCapability) and provider.supports_llama_swap_compatibility:
                return await self._run_llama_swap_probes(provider, provider, request)
            result = await asyncio.wait_for(self._fetch_result(provider), timeout=request.timeout_seconds)
            return self._compose(
                ProviderDraftModelTestOutcome(
                    models=result.models,
                    warnings=result.warnings,
                    model_test_status=ProviderDraftModelTestStatus.SUCCESS,
                )
            )
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            raise self._safe_exception(ProviderErrorCode.DRAFT_TEST_TIMEOUT) from None
        except Exception as error:
            raise self._map_exception(error) from None
