"""Coverage for the test-only runtime-resource fatal injection hook (real-subprocess-resource-exit).

Real-subprocess tests trigger a runtime fatal from outside the process by setting
`FILOMESA_TEST_INJECT_RUNTIME_FATAL_AFTER_SECONDS` before launch; this in-process
suite proves the hook is inert unless that env var is set, and that when set it hands
exactly one fatal identity into the existing fallback-runtime-fatal-handoff consumer contract after the
configured delay.
"""

import asyncio
from contextlib import ExitStack
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI

from filomesa.domain.value_objects.durable_runtime_contract import SupervisorState
from filomesa.infrastructure.server.lifecycle import lifespan
from filomesa.infrastructure.server.runtime_fatal_test_injector import _ENV_VAR, _TEST_CAUSE
from tests.unit.infrastructure.server.lifecycle_test_utils import apply_lifespan_patches


@pytest.mark.asyncio
async def test_injection_is_a_no_op_when_env_var_is_unset(
    app: FastAPI,
    mock_db_manager: MagicMock,
    mock_database_provisioning_manager: MagicMock,
    mock_openai_client: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(_ENV_VAR, raising=False)
    with ExitStack() as stack:
        apply_lifespan_patches(stack, mock_db_manager, mock_database_provisioning_manager, mock_openai_client)
        async with lifespan(app):
            await asyncio.sleep(0)
            assert getattr(app.state, "runtime_fatal_test_injection_task", None) is None
            assert app.state.runtime_ready is True
            assert app.state.runtime_supervisor_state.state == SupervisorState.RUNNING


@pytest.mark.asyncio
async def test_injection_drives_runtime_fatal_after_configured_delay(
    app: FastAPI,
    mock_db_manager: MagicMock,
    mock_database_provisioning_manager: MagicMock,
    mock_openai_client: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(_ENV_VAR, "0")
    with ExitStack() as stack:
        apply_lifespan_patches(stack, mock_db_manager, mock_database_provisioning_manager, mock_openai_client)
        async with lifespan(app):
            injection_task = app.state.runtime_fatal_test_injection_task
            await injection_task

            consumer = app.state.runtime_fatal_consumer
            while consumer.cleanup_task is None:
                await asyncio.sleep(0)
            await consumer.cleanup_task

            assert app.state.runtime_ready is False
            assert app.state.runtime_supervisor_state.state == SupervisorState.FAILED_RUNTIME
            assert app.state.runtime_supervisor_state.primary_cause == _TEST_CAUSE
