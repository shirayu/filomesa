"""`recovery.fallback-fatal-handoff` / `recovery.runtime-fatal-handoff` consumer coverage.

Exercises the production RuntimeFatalCleanupCoordinator through a real `lifespan()` run:
a runtime-resource fatal handed to `app.state.runtime_resource_supervisor` must become
unready exactly once, run bounded cleanup exactly once even under duplicate/competing
identities, and converge to `FAILED_RUNTIME` with the first identity preserved.
"""

import asyncio
from contextlib import ExitStack
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import SupervisorEvent, SupervisorState
from filomesa.infrastructure.server.lifecycle import _wait_for_fatal_cleanup_to_settle, lifespan
from filomesa.infrastructure.server.runtime_resource_fatal_consumer import RuntimeFatalCleanupCoordinator
from filomesa.infrastructure.server.runtime_supervisor_lock import RuntimeSupervisorLock
from filomesa.presentation.dependencies.infrastructure_dependencies import get_runtime_resource_supervisor
from tests.unit.conftest import make_request
from tests.unit.infrastructure.server.lifecycle_test_utils import apply_lifespan_patches


async def _run_until_fatal_settles(app: FastAPI) -> None:
    consumer = app.state.runtime_fatal_consumer
    while consumer.cleanup_task is None:
        await asyncio.sleep(0)
    await consumer.cleanup_task


@pytest.mark.asyncio
async def test_runtime_resource_fatal_becomes_unready_and_reaches_failed_runtime(
    app: FastAPI,
    mock_db_manager: MagicMock,
    mock_database_provisioning_manager: MagicMock,
    mock_openai_client: MagicMock,
) -> None:
    with ExitStack() as stack:
        apply_lifespan_patches(stack, mock_db_manager, mock_database_provisioning_manager, mock_openai_client)
        async with lifespan(app):
            assert app.state.runtime_ready is True
            supervisor = get_runtime_resource_supervisor(make_request(app.state))

            supervisor.emit_runtime_resource_fatal(cause="stream-resource-fatal")
            await _run_until_fatal_settles(app)

            assert app.state.runtime_ready is False
            assert app.state.runtime_supervisor_state.state == SupervisorState.FAILED_RUNTIME
            assert app.state.runtime_supervisor_state.primary_cause == "stream-resource-fatal"


@pytest.mark.asyncio
async def test_duplicate_and_competing_fatal_identities_keep_first_identity_and_run_cleanup_once(
    app: FastAPI,
    mock_db_manager: MagicMock,
    mock_database_provisioning_manager: MagicMock,
    mock_openai_client: MagicMock,
) -> None:
    """Exactly-once: a second, different cause must not replace the first and must not
    start a second bounded-cleanup pass."""
    cleanup_may_finish = asyncio.Event()

    async def slow_close() -> None:
        await cleanup_may_finish.wait()

    mock_db_manager.close = AsyncMock(side_effect=slow_close)

    with ExitStack() as stack:
        apply_lifespan_patches(stack, mock_db_manager, mock_database_provisioning_manager, mock_openai_client)
        async with lifespan(app):
            supervisor = get_runtime_resource_supervisor(make_request(app.state))
            coordinator = app.state.runtime_fatal_consumer

            supervisor.emit_runtime_resource_fatal(cause="first-fatal")
            first_cleanup_task = None
            while first_cleanup_task is None:
                await asyncio.sleep(0)
                first_cleanup_task = coordinator.cleanup_task

            # Cleanup is still in flight (blocked on slow_close): competing/duplicate
            # identities arriving now must be folded in as secondary causes without
            # starting a second cleanup pass or replacing the first identity.
            supervisor.emit_runtime_resource_fatal(cause="second-fatal")
            supervisor.emit_runtime_resource_fatal(cause="first-fatal")
            await asyncio.sleep(0)
            assert coordinator.cleanup_task is first_cleanup_task

            cleanup_may_finish.set()
            await first_cleanup_task

            assert app.state.runtime_supervisor_state.primary_cause == "first-fatal"
            assert "second-fatal" in app.state.runtime_supervisor_state.secondary_causes
            assert app.state.runtime_supervisor_state.state == SupervisorState.FAILED_RUNTIME


@pytest.mark.asyncio
async def test_late_fatal_during_clean_stop_does_not_start_a_second_cleanup(
    app: FastAPI,
    mock_db_manager: MagicMock,
    mock_database_provisioning_manager: MagicMock,
    mock_openai_client: MagicMock,
) -> None:
    """A runtime fatal that arrives while clean-stop cleanup is already in flight must
    become a secondary cause on the clean-stop cleanup, not start its own bounded
    cleanup pass (the runtime-fatal-stop-race-fix stop race: clean-stop owns cleanup once STOP has
    already been consumed, so a late fatal must not compete for it)."""
    clean_cleanup_may_finish = asyncio.Event()

    async def slow_close() -> None:
        await clean_cleanup_may_finish.wait()

    mock_db_manager.close = AsyncMock(side_effect=slow_close)

    with ExitStack() as stack:
        apply_lifespan_patches(stack, mock_db_manager, mock_database_provisioning_manager, mock_openai_client)
        lifespan_cm = lifespan(app)
        await lifespan_cm.__aenter__()
        supervisor = get_runtime_resource_supervisor(make_request(app.state))
        coordinator = app.state.runtime_fatal_consumer

        exit_task = asyncio.ensure_future(lifespan_cm.__aexit__(None, None, None))
        while app.state.runtime_supervisor_state.state != SupervisorState.STOPPING_CLEAN:
            await asyncio.sleep(0)

        # Clean-stop cleanup is now in flight (blocked on slow_close). A runtime fatal
        # that arrives here must not start its own bounded-cleanup task.
        supervisor.emit_runtime_resource_fatal(cause="late-runtime-fatal")
        await asyncio.sleep(0)
        assert coordinator.cleanup_task is None

        clean_cleanup_may_finish.set()
        await exit_task

        assert app.state.runtime_supervisor_state.state == SupervisorState.STOPPED
        assert app.state.runtime_supervisor_state.primary_cause == "clean-stop"
        assert "late-runtime-fatal" in app.state.runtime_supervisor_state.secondary_causes


@pytest.mark.asyncio
async def test_bounded_cleanup_timeout_still_reaches_shutdown_complete(
    app: FastAPI,
    mock_db_manager: MagicMock,
    mock_database_provisioning_manager: MagicMock,
    mock_openai_client: MagicMock,
) -> None:
    """A cleanup step that never returns must not block convergence past the bound."""
    app.state.settings = app.state.settings.model_copy(
        update={"maintenance": app.state.settings.maintenance.model_copy(update={"shutdown_grace_seconds": 0})}
    )

    async def hang_forever() -> None:
        await asyncio.sleep(10)  # lint: allow-real-sleep - simulated hang; only must outlast the shutdown bound

    mock_db_manager.close = AsyncMock(side_effect=hang_forever)

    with ExitStack() as stack:
        apply_lifespan_patches(stack, mock_db_manager, mock_database_provisioning_manager, mock_openai_client)
        async with lifespan(app):
            supervisor = get_runtime_resource_supervisor(make_request(app.state))
            supervisor.emit_runtime_resource_fatal(cause="resource-timeout-fatal")
            await _run_until_fatal_settles(app)

            assert app.state.runtime_ready is False
            assert app.state.runtime_supervisor_state.state == SupervisorState.FAILED_RUNTIME


@pytest.mark.asyncio
async def test_late_fatal_after_terminal_cleanup_is_dropped(app: FastAPI) -> None:
    """A late fire-and-forget fatal after terminal cleanup must not crash the task."""
    lock = RuntimeSupervisorLock()
    await lock.consume(SupervisorEvent.START)
    await lock.consume(SupervisorEvent.STARTUP_SUCCEEDED)
    await lock.consume(SupervisorEvent.RUNTIME_FATAL, cause="primary-fatal")
    await lock.consume(SupervisorEvent.SHUTDOWN_COMPLETE, resource_count=0)
    coordinator = RuntimeFatalCleanupCoordinator(
        app=app,
        lock=lock,
        cleanup_timeout_seconds=1,
    )
    done_task = asyncio.create_task(asyncio.sleep(0))
    await done_task
    coordinator._cleanup_task = done_task

    await coordinator._consume_and_maybe_start_cleanup("late-fatal")

    assert coordinator.cleanup_task is done_task


@pytest.mark.asyncio
async def test_invalid_fatal_is_reraised_when_no_terminal_cleanup_task(app: FastAPI) -> None:
    """Only a completed cleanup task proves the fatal is a harmless late duplicate."""
    coordinator = RuntimeFatalCleanupCoordinator(
        app=app,
        lock=RuntimeSupervisorLock(),
        cleanup_timeout_seconds=1,
    )

    with pytest.raises(AppException):
        await coordinator._consume_and_maybe_start_cleanup("invalid-before-start")


@pytest.mark.asyncio
async def test_bounded_cleanup_records_cleanup_failures_as_secondary_fatal_causes(app: FastAPI) -> None:
    lock = RuntimeSupervisorLock()
    await lock.consume(SupervisorEvent.START)
    await lock.consume(SupervisorEvent.STARTUP_SUCCEEDED)
    await lock.consume(SupervisorEvent.RUNTIME_FATAL, cause="primary-fatal")
    coordinator = RuntimeFatalCleanupCoordinator(
        app=app,
        lock=lock,
        cleanup_timeout_seconds=1,
    )

    with patch(
        "filomesa.infrastructure.server.lifecycle.cleanup_services",
        new=AsyncMock(return_value=("database:RuntimeError",)),
    ):
        await coordinator._run_bounded_cleanup()

    assert app.state.runtime_supervisor_state.state == SupervisorState.FAILED_RUNTIME
    assert app.state.runtime_supervisor_state.primary_cause == "primary-fatal"
    assert "database:RuntimeError" in app.state.runtime_supervisor_state.secondary_causes


@pytest.mark.asyncio
async def test_wait_for_fatal_cleanup_returns_when_consumer_is_absent(app: FastAPI) -> None:
    assert not hasattr(app.state, "runtime_fatal_consumer")

    await _wait_for_fatal_cleanup_to_settle(app)

    assert not hasattr(app.state, "runtime_fatal_consumer")


@pytest.mark.asyncio
async def test_wait_for_fatal_cleanup_returns_when_no_cleanup_task(app: FastAPI) -> None:
    coordinator = RuntimeFatalCleanupCoordinator(
        app=app,
        lock=RuntimeSupervisorLock(),
        cleanup_timeout_seconds=1,
    )
    app.state.runtime_fatal_consumer = coordinator
    assert coordinator.cleanup_task is None

    await _wait_for_fatal_cleanup_to_settle(app)

    assert coordinator.cleanup_task is None
