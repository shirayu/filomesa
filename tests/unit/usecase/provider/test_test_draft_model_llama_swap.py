"""Independent model and version probe outcomes for llama-swap draft tests."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.codes import ProviderErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.llama_swap_version import (
    LlamaSwapCompatibility,
    LlamaSwapEligibility,
    LlamaSwapEligibilityReason,
    evaluate_llama_swap_version,
    unknown_llama_swap_compatibility,
)
from filomesa.domain.value_objects.provider_draft_model_test import (
    ProviderDraftModelTestOutcome,
    ProviderDraftModelTestResult,
    ProviderDraftModelTestStatus,
    ProviderDraftModelTestWarningCode,
)
from filomesa.usecase.provider.test_draft_model import (
    ProviderDraftModelTestUseCase,
    ProviderDraftModelTestUseCaseRequest,
)

ModelProbe = Callable[[], Awaitable[ProviderDraftModelTestResult]]
VersionProbe = Callable[[], Awaitable[LlamaSwapCompatibility]]


def _LlamaSwapProvider(model: ModelProbe, version: VersionProbe) -> LLMProviderInterface:  # noqa: N802
    provider = MagicMock(spec=LLMProviderInterface)
    provider.supports_llama_swap_compatibility = True
    provider.get_draft_model_test_result = AsyncMock(spec=object, side_effect=model)
    provider.get_llama_swap_compatibility = AsyncMock(spec=object, side_effect=version)
    return provider


def _models(*ids: str, warnings: list[ProviderDraftModelTestWarningCode] | None = None) -> ModelProbe:
    async def probe() -> ProviderDraftModelTestResult:
        return ProviderDraftModelTestResult(models=list(ids), warnings=warnings or [])

    return probe


def _model_error(code: ProviderErrorCode) -> ModelProbe:
    async def probe() -> ProviderDraftModelTestResult:
        raise AppException(code, "safe")

    return probe


def _version(text: str) -> VersionProbe:
    async def probe() -> LlamaSwapCompatibility:
        return evaluate_llama_swap_version(text)

    return probe


def _version_unknown(reason: LlamaSwapEligibilityReason) -> VersionProbe:
    async def probe() -> LlamaSwapCompatibility:
        return unknown_llama_swap_compatibility(reason)

    return probe


async def _never() -> None:
    await asyncio.Event().wait()


def _stalled(cancelled: asyncio.Event, started: asyncio.Event | None = None) -> Callable[[], Awaitable[Any]]:
    async def probe() -> Any:
        if started is not None:
            started.set()
        try:
            await _never()
        finally:
            cancelled.set()
        raise AssertionError("unreachable")

    return probe


def _usecase(provider: LLMProviderInterface, uow: MagicMock | None = None) -> ProviderDraftModelTestUseCase:
    def factory(_config: ProviderConfig, _api_key: str | None) -> LLMProviderInterface:
        return provider

    return ProviderDraftModelTestUseCase(uow or MagicMock(spec=UnitOfWorkInterface), factory)


def _request(timeout: int = 5) -> ProviderDraftModelTestUseCaseRequest:
    return ProviderDraftModelTestUseCaseRequest(
        provider_type="llama_swap", base_url="https://draft.example", timeout_seconds=timeout
    )


def _compat(version: str | None, eligibility: str, reason: str | None) -> dict[str, object]:
    return {
        "actual_version": version,
        "eligibility": eligibility,
        "minimum_supported_version": "v278",
        "reason": reason,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("v262", _compat("v262", "unsupported", "below_minimum")),
        ("v277", _compat("v277", "unsupported", "below_minimum")),
        ("v278", _compat("v278", "supported", None)),
        ("dev-build", _compat("dev-build", "unknown", "version_unparseable")),
    ],
)
@pytest.mark.parametrize(
    ("model", "models", "warnings"),
    [
        (_models("a", "b"), ["a", "b"], []),
        (
            _models("a", warnings=[ProviderDraftModelTestWarningCode.MODEL_ENTRY_SKIPPED]),
            ["a"],
            [ProviderDraftModelTestWarningCode.MODEL_ENTRY_SKIPPED],
        ),
        (_models(), [], []),
    ],
)
async def test_model_success_is_independent_of_every_eligibility(
    version: str,
    expected: dict[str, object],
    model: ModelProbe,
    models: list[str],
    warnings: list[ProviderDraftModelTestWarningCode],
) -> None:
    result = await _usecase(_LlamaSwapProvider(model, _version(version))).execute(_request())

    assert result.models == models
    assert result.warnings == warnings
    assert result.model_test_status == ProviderDraftModelTestStatus.SUCCESS
    assert result.model_test_error_code is None
    assert result.llama_swap_compatibility is not None
    assert result.llama_swap_compatibility.model_dump(mode="json") == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "code",
    [
        ProviderErrorCode.DRAFT_TEST_TIMEOUT,
        ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE,
        ProviderErrorCode.DRAFT_TEST_MALFORMED_RESPONSE,
    ],
)
async def test_model_failure_keeps_successful_version_result(code: ProviderErrorCode) -> None:
    result = await _usecase(_LlamaSwapProvider(_model_error(code), _version("v278"))).execute(_request())

    assert result.models == []
    assert result.warnings == []
    assert result.model_test_status == ProviderDraftModelTestStatus.ERROR
    assert result.model_test_error_code == code
    assert result.llama_swap_compatibility is not None
    assert result.llama_swap_compatibility.model_dump(mode="json") == _compat("v278", "supported", None)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reason",
    [
        LlamaSwapEligibilityReason.VERSION_TIMEOUT,
        LlamaSwapEligibilityReason.VERSION_UPSTREAM_UNAVAILABLE,
        LlamaSwapEligibilityReason.VERSION_MALFORMED_RESPONSE,
    ],
)
async def test_version_failure_keeps_successful_model_list(reason: LlamaSwapEligibilityReason) -> None:
    result = await _usecase(_LlamaSwapProvider(_models("a"), _version_unknown(reason))).execute(_request())

    assert result.models == ["a"]
    assert result.model_test_status == ProviderDraftModelTestStatus.SUCCESS
    assert result.llama_swap_compatibility is not None
    assert result.llama_swap_compatibility.model_dump(mode="json") == _compat(None, "unknown", reason.value)


@pytest.mark.asyncio
async def test_both_probes_failing_returns_both_outcomes() -> None:
    provider = _LlamaSwapProvider(
        _model_error(ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE),
        _version_unknown(LlamaSwapEligibilityReason.VERSION_UPSTREAM_UNAVAILABLE),
    )

    result = await _usecase(provider).execute(_request())

    assert result.model_test_error_code == ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE
    assert result.llama_swap_compatibility is not None
    assert result.llama_swap_compatibility.reason is LlamaSwapEligibilityReason.VERSION_UPSTREAM_UNAVAILABLE


@pytest.mark.asyncio
async def test_deadline_preserves_completed_model_and_cancels_stalled_version() -> None:
    cancelled = asyncio.Event()
    provider = _LlamaSwapProvider(_models("a"), _stalled(cancelled))

    result = await _usecase(provider).execute(_request(timeout=1))

    assert result.models == ["a"]
    assert result.model_test_status == ProviderDraftModelTestStatus.SUCCESS
    assert result.llama_swap_compatibility is not None
    assert result.llama_swap_compatibility.eligibility is LlamaSwapEligibility.UNKNOWN
    assert result.llama_swap_compatibility.reason is LlamaSwapEligibilityReason.VERSION_TIMEOUT
    assert cancelled.is_set()


@pytest.mark.asyncio
async def test_deadline_preserves_completed_version_and_cancels_stalled_model() -> None:
    cancelled = asyncio.Event()
    provider = _LlamaSwapProvider(_stalled(cancelled), _version("v262"))

    result = await _usecase(provider).execute(_request(timeout=1))

    assert result.model_test_status == ProviderDraftModelTestStatus.ERROR
    assert result.model_test_error_code == ProviderErrorCode.DRAFT_TEST_TIMEOUT
    assert result.llama_swap_compatibility is not None
    assert result.llama_swap_compatibility.eligibility is LlamaSwapEligibility.UNSUPPORTED
    assert cancelled.is_set()


@pytest.mark.asyncio
async def test_deadline_with_neither_probe_completed_reports_both_timeouts() -> None:
    model_cancelled = asyncio.Event()
    version_cancelled = asyncio.Event()
    provider = _LlamaSwapProvider(_stalled(model_cancelled), _stalled(version_cancelled))

    result = await _usecase(provider).execute(_request(timeout=1))

    assert result.model_test_error_code == ProviderErrorCode.DRAFT_TEST_TIMEOUT
    assert result.llama_swap_compatibility is not None
    assert result.llama_swap_compatibility.reason is LlamaSwapEligibilityReason.VERSION_TIMEOUT
    assert model_cancelled.is_set()
    assert version_cancelled.is_set()


@pytest.mark.asyncio
async def test_caller_cancellation_cancels_and_awaits_both_probes() -> None:
    model_cancelled = asyncio.Event()
    version_cancelled = asyncio.Event()
    model_started = asyncio.Event()
    version_started = asyncio.Event()
    provider = _LlamaSwapProvider(
        _stalled(model_cancelled, model_started), _stalled(version_cancelled, version_started)
    )
    task = asyncio.create_task(_usecase(provider).execute(_request(timeout=30)))
    await model_started.wait()
    await version_started.wait()

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert model_cancelled.is_set()
    assert version_cancelled.is_set()


@pytest.mark.asyncio
async def test_unexpected_model_fault_keeps_http_error_contract() -> None:
    async def broken() -> ProviderDraftModelTestResult:
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "boom")

    with pytest.raises(AppException) as exc_info:
        await _usecase(_LlamaSwapProvider(broken, _version("v278"))).execute(_request())

    assert exc_info.value.error_code is ProviderErrorCode.DRAFT_TEST_UNSUPPORTED


@pytest.mark.asyncio
async def test_non_llama_swap_provider_returns_null_compatibility_and_keeps_errors() -> None:
    provider = MagicMock(spec=LLMProviderInterface)
    provider.get_draft_model_test_result = AsyncMock(
        spec=object, return_value=ProviderDraftModelTestResult(models=["a"], warnings=[])
    )
    request = ProviderDraftModelTestUseCaseRequest(provider_type="openai_compatible", base_url="https://draft.example")

    result = await _usecase(provider).execute(request)

    assert result.llama_swap_compatibility is None
    assert result.model_test_status == ProviderDraftModelTestStatus.SUCCESS

    provider.get_draft_model_test_result = AsyncMock(
        spec=object, side_effect=AppException(ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE, "down")
    )
    with pytest.raises(AppException) as exc_info:
        await _usecase(provider).execute(request)
    assert exc_info.value.error_code is ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE


@pytest.mark.parametrize(
    "fields",
    [
        {"model_test_status": "success", "model_test_error_code": ProviderErrorCode.DRAFT_TEST_TIMEOUT},
        {"model_test_status": "error"},
        {"model_test_status": "error", "model_test_error_code": ProviderErrorCode.DRAFT_TEST_UNSUPPORTED},
        {"model_test_status": "error", "model_test_error_code": ProviderErrorCode.PROVIDER_NOT_FOUND},
        {
            "model_test_status": "error",
            "model_test_error_code": ProviderErrorCode.DRAFT_TEST_TIMEOUT,
            "models": ["a"],
        },
    ],
)
def test_inconsistent_model_outcome_is_rejected(fields: dict[str, object]) -> None:
    payload: dict[str, object] = {"models": [], "warnings": [], **fields}
    with pytest.raises(ValueError):
        ProviderDraftModelTestOutcome.model_validate(payload)
