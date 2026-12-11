"""Contract tests for unsaved provider draft model tests."""

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import SecretStr

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.provider_config_command import ProviderConfigCommandRepositoryInterface
from filomesa.domain.repositories.provider_config_query import ProviderConfigQueryRepositoryInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.provider_draft_model_test import (
    ProviderDraftModelTestResult,
    ProviderDraftModelTestWarningCode,
)
from filomesa.usecase.provider.test_draft_model import (
    ProviderDraftModelTestUseCase,
    ProviderDraftModelTestUseCaseRequest,
)


class _Query:
    def __init__(self, provider: ProviderConfig | None, api_key: str | None) -> None:
        self.get_by_id = AsyncMock(spec=ProviderConfigQueryRepositoryInterface, return_value=provider)
        self.get_api_key = AsyncMock(spec=ProviderConfigQueryRepositoryInterface, return_value=api_key)


def _unit_of_work(provider: ProviderConfig | None = None, api_key: str | None = None) -> MagicMock:
    uow = MagicMock(spec=UnitOfWorkInterface)
    uow.provider_config_query = _Query(provider, api_key)
    uow.provider_config_command = MagicMock(spec=ProviderConfigCommandRepositoryInterface)
    uow.commit = AsyncMock(spec=UnitOfWorkInterface.commit)
    uow.enter_count = 0

    async def enter() -> MagicMock:
        uow.enter_count += 1
        return uow

    uow.__aenter__ = AsyncMock(spec=object, side_effect=enter)
    uow.__aexit__ = AsyncMock(spec=object, return_value=None)
    return uow


def _draft_provider(result: ProviderDraftModelTestResult | Exception) -> LLMProviderInterface:
    async def fetch_result() -> ProviderDraftModelTestResult:
        if isinstance(result, Exception):
            raise result
        return result

    provider = MagicMock(spec=LLMProviderInterface)
    provider.get_draft_model_test_result = AsyncMock(spec=object, side_effect=fetch_result)
    return provider


def _saved_provider() -> ProviderConfig:
    now = datetime.now(UTC)
    return ProviderConfig(
        id="saved",
        name="Saved",
        provider_type="openai_compatible",
        base_url="https://saved.example",
        created_at=now,
        updated_at=now,
    )


def _usecase(
    uow: UnitOfWorkInterface,
    provider: LLMProviderInterface,
    captured: dict[str, object],
) -> ProviderDraftModelTestUseCase:
    def factory(config: ProviderConfig, api_key: str | None) -> LLMProviderInterface:
        captured["config"] = config
        captured["api_key"] = api_key
        return provider

    return ProviderDraftModelTestUseCase(uow, factory)


@pytest.mark.asyncio
async def test_create_draft_uses_input_key_without_persistence() -> None:
    uow = _unit_of_work()
    captured: dict[str, object] = {}
    usecase = _usecase(
        uow,
        _draft_provider(ProviderDraftModelTestResult(models=["model-a"], warnings=[])),
        captured,
    )

    result = await usecase.execute(
        ProviderDraftModelTestUseCaseRequest(
            provider_type="openai_compatible",
            base_url="https://draft.example",
            api_key=SecretStr("sentinel-key"),
        )
    )

    assert result.models == ["model-a"]
    assert captured["api_key"] == "sentinel-key"
    assert isinstance(captured["config"], ProviderConfig)
    assert captured["config"].id == "draft-test-provider"
    assert captured["config"].stream_first_token_timeout_seconds == (
        SystemConfigDefaults.LLM_PROVIDER_STREAM_FIRST_TOKEN_TIMEOUT
    )
    assert captured["config"].stream_inter_chunk_timeout_seconds == (
        SystemConfigDefaults.LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT
    )
    assert uow.enter_count == 0
    uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_edit_omitted_key_reads_existing_credential_without_commit() -> None:
    uow = _unit_of_work(_saved_provider(), "stored-key")
    captured: dict[str, object] = {}
    usecase = _usecase(
        uow,
        _draft_provider(ProviderDraftModelTestResult(models=[], warnings=[])),
        captured,
    )

    await usecase.execute(
        ProviderDraftModelTestUseCaseRequest(
            provider_id="saved",
            provider_type="openai_compatible",
            base_url="https://draft.example",
        )
    )

    assert captured["api_key"] == "stored-key"
    uow.provider_config_query.get_api_key.assert_awaited_once_with("saved")
    uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_edit_null_key_disables_credential_fallback() -> None:
    uow = _unit_of_work(_saved_provider(), "stored-key")
    captured: dict[str, object] = {}
    usecase = _usecase(
        uow,
        _draft_provider(ProviderDraftModelTestResult(models=[], warnings=[])),
        captured,
    )

    await usecase.execute(
        ProviderDraftModelTestUseCaseRequest(
            provider_id="saved",
            provider_type="openai_compatible",
            base_url="https://draft.example",
            api_key=None,
        )
    )

    assert captured["api_key"] is None
    uow.provider_config_query.get_api_key.assert_not_awaited()


@pytest.mark.asyncio
async def test_partial_result_keeps_only_closed_warning_code() -> None:
    uow = _unit_of_work()
    captured: dict[str, object] = {}
    usecase = _usecase(
        uow,
        _draft_provider(
            ProviderDraftModelTestResult(
                models=["valid-model"],
                warnings=[ProviderDraftModelTestWarningCode.MODEL_ENTRY_SKIPPED],
            )
        ),
        captured,
    )

    result = await usecase.execute(
        ProviderDraftModelTestUseCaseRequest(provider_type="llama_swap", base_url="https://draft.example")
    )

    assert result.models == ["valid-model"]
    assert result.warnings == [ProviderDraftModelTestWarningCode.MODEL_ENTRY_SKIPPED]


@pytest.mark.asyncio
async def test_timeout_cancels_upstream_task_and_returns_safe_error() -> None:
    cancelled = asyncio.Event()

    async def stalled_result() -> ProviderDraftModelTestResult:
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()
        raise AssertionError("unreachable")

    provider = MagicMock(spec=LLMProviderInterface)
    provider.get_draft_model_test_result = AsyncMock(spec=object, side_effect=stalled_result)
    usecase = _usecase(_unit_of_work(), provider, {})

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            ProviderDraftModelTestUseCaseRequest(
                provider_type="openai_compatible",
                base_url="https://draft.example",
                timeout_seconds=1,
            )
        )

    assert exc_info.value.error_code is ProviderErrorCode.DRAFT_TEST_TIMEOUT
    assert cancelled.is_set()
    assert "sentinel" not in str(exc_info.value)
