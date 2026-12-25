"""Tests for chat use case dependency providers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from unittest.mock import MagicMock

import pytest

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.presentation.dependencies import (
    chat_usecase_dependencies as chat_deps,
)
from tests.factories import make_typed_double


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("getter_name", "usecase_attr", "args"),
    [
        ("get_chat_domain_service", "ChatDomainService", ("chat_service",)),
        (
            "get_list_models_usecase",
            "ListModelsUseCase",
            ("chat_domain_service", "provider_registry", "uow", "litellm_catalog", "provider_model_list_cache"),
        ),
        (
            "get_list_model_catalog_usecase",
            "ListModelCatalogUseCase",
            ("uow", "provider_registry", "litellm_catalog"),
        ),
        ("get_copy_model_annotation_usecase", "CopyModelAnnotationUseCase", ("uow", "provider_registry")),
        (
            "get_chat_completion_usecase",
            "ChatCompletionUseCase",
            ("chat_domain_service", "provider_registry"),
        ),
        ("get_list_chat_sessions_usecase", "ListChatSessionsUseCase", ("uow",)),
        ("get_get_chat_history_usecase", "GetChatHistoryUseCase", ("uow",)),
        ("get_get_chat_session_metadata_usecase", "GetChatSessionMetadataUseCase", ("chat_session_query",)),
        ("get_get_chat_session_statistics_usecase", "GetChatSessionStatisticsUseCase", ("uow",)),
        ("get_delete_chat_session_usecase", "DeleteChatSessionUseCase", ("uow", "storage")),
        ("get_update_chat_session_title_usecase", "UpdateChatSessionTitleUseCase", ("uow",)),
        (
            "get_stream_running_models_usecase",
            "StreamRunningModelsUseCase",
            ("provider_registry", "provider_model_list_cache"),
        ),
        ("get_load_model_usecase", "LoadModelUseCase", ("provider_registry",)),
        ("get_delete_chat_message_usecase", "DeleteChatMessageUseCase", ("uow", "storage")),
        ("get_delete_chat_messages_usecase", "DeleteChatMessagesUseCase", ("uow", "storage")),
        ("get_search_chat_messages_usecase", "SearchChatMessagesUseCase", ("uow",)),
        ("get_search_all_chat_messages_usecase", "SearchAllChatMessagesUseCase", ("uow",)),
        ("get_runtime_history_usecase", "GetRuntimeHistoryUseCase", ("uow",)),
        ("get_probe_runtime_history_usecase", "ProbeRuntimeHistoryUseCase", ("uow",)),
        ("get_system_one_usecase", "SystemOneUseCase", ("provider_registry", "list_models", "uow", "storage")),
    ],
)
async def test_chat_usecase_dependencies(
    monkeypatch: pytest.MonkeyPatch, getter_name: str, usecase_attr: str, args: tuple[str, ...]
) -> None:
    """Chat dependency providers should construct use cases with expected dependencies."""
    usecase_mock = MagicMock(return_value=object())
    monkeypatch.setattr(chat_deps, usecase_attr, usecase_mock)

    kwargs: dict[str, object] = {name: object() for name in args}
    getter: Callable[..., Awaitable[object]] = getattr(chat_deps, getter_name)
    result = await getter(**kwargs)

    if getter_name == "get_chat_completion_usecase":
        usecase_mock.assert_called_once()
        call_args = usecase_mock.call_args
        assert call_args.args == (kwargs["chat_domain_service"], kwargs["provider_registry"])
        assert callable(call_args.kwargs["provider_chat_domain_service_factory"])
    else:
        usecase_mock.assert_called_once_with(*[kwargs[name] for name in args])
    assert result is usecase_mock.return_value


@pytest.mark.asyncio
async def test_stop_persisted_stream_dependency_receives_uow_and_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    usecase_mock = MagicMock(return_value=object())
    monkeypatch.setattr(chat_deps, "StopPersistedStreamUseCase", usecase_mock)
    uow = make_typed_double(UnitOfWorkInterface)
    registry = make_typed_double(ChatStreamRegistryInterface)

    result = await chat_deps.get_stop_persisted_stream_usecase(uow=uow, stream_registry=registry)

    usecase_mock.assert_called_once_with(uow, registry)
    assert result is usecase_mock.return_value


@pytest.mark.asyncio
async def test_unload_model_dependency_receives_uow_and_provider_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """UnloadModelUseCase is coordination-guarded and takes keyword-only uow/provider_registry."""
    usecase_mock = MagicMock(return_value=object())
    monkeypatch.setattr(chat_deps, "UnloadModelUseCase", usecase_mock)
    uow = make_typed_double(SqlAlchemyUnitOfWork)
    registry = make_typed_double(ProviderRegistryInterface)

    result = await chat_deps.get_unload_model_usecase(uow=uow, provider_registry=registry)

    usecase_mock.assert_called_once_with(uow=uow, provider_registry=registry)
    assert result is usecase_mock.return_value


@pytest.mark.asyncio
async def test_chat_completion_usecase_factory_produces_chat_domain_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The provider_chat_domain_service_factory passed to ChatCompletionUseCase should wrap the provider."""
    from filomesa.domain.services.chat_service import ChatDomainService as _ChatDomainService

    captured: dict[str, object] = {}

    def fake_usecase(chat_domain_service: object, provider_registry: object, **kwargs: object) -> object:
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(chat_deps, "ChatCompletionUseCase", fake_usecase)

    provider = MagicMock()
    await chat_deps.get_chat_completion_usecase(
        chat_domain_service=MagicMock(),
        provider_registry=MagicMock(),
    )

    factory = captured["provider_chat_domain_service_factory"]
    assert callable(factory)
    result = factory(provider)  # pyright: ignore[reportCallIssue]  # factory is typed as object; callable assert above confirms it
    assert isinstance(result, _ChatDomainService)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("getter_name", "usecase_attr", "kwargs_names", "passes_abort_timeout"),
    [
        ("get_save_chat_messages_usecase", "SaveChatMessagesUseCase", ("uow", "storage"), False),
        ("get_send_chat_message_usecase", "SendChatMessageUseCase", ("uow", "storage", "provider_registry"), True),
        (
            "get_continue_assistant_message_usecase",
            "ContinueAssistantMessageUseCase",
            ("uow", "storage", "provider_registry"),
            True,
        ),
    ],
)
async def test_chat_usecase_dependencies_with_media_settings(
    monkeypatch: pytest.MonkeyPatch,
    getter_name: str,
    usecase_attr: str,
    kwargs_names: tuple[str, ...],
    passes_abort_timeout: bool,
) -> None:
    usecase_mock = MagicMock(return_value=object())
    monkeypatch.setattr(chat_deps, usecase_attr, usecase_mock)

    kwargs: dict[str, object] = {name: MagicMock() for name in kwargs_names}
    resource_supervisor = MagicMock()
    settings = MagicMock()
    settings.media = MediaSettings()
    settings.chat_streaming.abort_persist_timeout_seconds = 2

    getter = getattr(chat_deps, getter_name)
    call_kwargs = {**kwargs, "settings": settings}
    if passes_abort_timeout:
        call_kwargs["resource_supervisor"] = resource_supervisor
    result = await getter(**call_kwargs)

    expected_args = [kwargs[name] for name in kwargs_names]
    expected_args.append(settings.media)
    if passes_abort_timeout:
        expected_args.append(2)
        usecase_mock.assert_called_once()
        assert usecase_mock.call_args.args == tuple(expected_args)
        assert usecase_mock.call_args.kwargs["resource_supervisor"] is resource_supervisor
    else:
        usecase_mock.assert_called_once_with(*expected_args)
    assert result is usecase_mock.return_value
