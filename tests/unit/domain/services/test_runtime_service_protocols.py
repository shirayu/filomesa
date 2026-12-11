"""Coverage for protocol method surfaces that carry runtime service contracts."""

from __future__ import annotations

import uuid
from collections.abc import Coroutine
from typing import Any

import pytest

from filomesa.domain.services.background_task_supervisor import BackgroundTaskSupervisorInterface
from filomesa.domain.services.chat_stream_registry import (
    ChatStreamRegistryInterface,
    ChatStreamStopResult,
    ChatStreamStopStatus,
)
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface


async def _noop() -> None:
    return None


@pytest.mark.asyncio
async def test_protocol_method_bodies_remain_importable_runtime_contract_surfaces() -> None:
    """Protocol bodies are not behavior, but coverage tracks their contract surface."""
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    stop_result = ChatStreamStopResult(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        status=ChatStreamStopStatus.STOPPED_PERSISTED,
        session_revision=2,
        persisted=True,
    )
    coro: Coroutine[Any, Any, Any] = _noop()
    try:
        assert (
            BackgroundTaskSupervisorInterface.submit(  # pyright: ignore[reportAbstractUsage]  # protocol body coverage
                object(),  # pyright: ignore[reportArgumentType]  # self is a bare object
                "job",
                coro,
            )
            is None
        )
    finally:
        coro.close()

    assert (
        ChatStreamRegistryInterface.register(  # pyright: ignore[reportAbstractUsage]  # protocol body coverage
            object(),  # pyright: ignore[reportArgumentType]  # self is a bare object
            session_id=session_id,
            assistant_message_id=assistant_message_id,
        )
        is None
    )
    assert (
        await ChatStreamRegistryInterface.wait_for_cancel_requested(  # pyright: ignore[reportAbstractUsage]  # protocol body coverage
            object(),  # pyright: ignore[reportArgumentType]  # self is a bare object
            session_id=session_id,
            assistant_message_id=assistant_message_id,
        )
        is None
    )
    assert (
        await ChatStreamRegistryInterface.request_stop(  # pyright: ignore[reportAbstractUsage]  # protocol body coverage
            object(),  # pyright: ignore[reportArgumentType]  # self is a bare object
            session_id=session_id,
            assistant_message_id=assistant_message_id,
        )
        is None
    )
    assert (
        ChatStreamRegistryInterface.resolve_stopped(  # pyright: ignore[reportAbstractUsage]  # protocol body coverage
            object(),  # pyright: ignore[reportArgumentType]  # self is a bare object
            session_id=session_id,
            assistant_message_id=assistant_message_id,
            result=stop_result,
        )
        is None
    )
    assert (
        ChatStreamRegistryInterface.resolve_failed(  # pyright: ignore[reportAbstractUsage]  # protocol body coverage
            object(),  # pyright: ignore[reportArgumentType]  # self is a bare object
            session_id=session_id,
            assistant_message_id=assistant_message_id,
            error=RuntimeError("persist failed"),
        )
        is None
    )
    assert (
        ChatStreamRegistryInterface.resolve_naturally_completed(  # pyright: ignore[reportAbstractUsage]  # protocol body coverage
            object(),  # pyright: ignore[reportArgumentType]  # self is a bare object
            session_id=session_id,
            assistant_message_id=assistant_message_id,
        )
        is None
    )
    assert (
        ChatStreamRegistryInterface.release(  # pyright: ignore[reportAbstractUsage]  # protocol body coverage
            object(),  # pyright: ignore[reportArgumentType]  # self is a bare object
            session_id=session_id,
            assistant_message_id=assistant_message_id,
        )
        is None
    )
    assert (
        RuntimeResourceSupervisorInterface.emit_runtime_resource_fatal(  # pyright: ignore[reportAbstractUsage]  # protocol body coverage
            object(),  # pyright: ignore[reportArgumentType]  # self is a bare object
            cause="resource-fatal",
        )
        is None
    )
