"""Tests for lifecycle exception-to-report conversion."""

from unittest.mock import AsyncMock, patch

import httpx2
import pytest
from fastapi import FastAPI

import filomesa.infrastructure.server.lifecycle as lifecycle
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupFailure,
    StartupFailureKind,
    StartupMessageKey,
    build_expected_startup_report,
)


@pytest.mark.asyncio
async def test_lifecycle_maps_unexpected_initialization_failure_to_internal_report(app: FastAPI) -> None:
    with (
        patch("filomesa.infrastructure.server.lifecycle.setup_logging"),
        patch("filomesa.infrastructure.server.lifecycle.get_logger"),
        patch.object(
            lifecycle,
            "_initialize_services",
            new=AsyncMock(side_effect=RuntimeError("initialization detail")),
        ),
        patch.object(lifecycle, "cleanup_services", new=AsyncMock(return_value=())),
    ):
        with pytest.raises(RuntimeError, match="Backend startup failed"):
            async with lifecycle.lifespan(app):
                pass

    report = app.state.startup_report_transport_state.primary
    assert report is not None
    assert report.kind is StartupFailureKind.INTERNAL
    assert report.origin.value == "unexpected"
    assert report.exception_type == "RuntimeError"


@pytest.mark.asyncio
async def test_lifecycle_preserves_startup_failure_from_recovery(app: FastAPI) -> None:
    report = build_expected_startup_report(
        kind=StartupFailureKind.RECOVERY,
        error_code=ServerErrorCode.INTERNAL_ERROR,
        message_key=StartupMessageKey.RECOVERY,
        check_id=StartupCheckId.RECOVERY,
    )
    startup_failure = StartupFailure(report, "recovery failed")

    with (
        patch("filomesa.infrastructure.server.lifecycle.setup_logging"),
        patch("filomesa.infrastructure.server.lifecycle.get_logger"),
        patch.object(lifecycle, "_initialize_services", new=AsyncMock()),
        patch.object(
            lifecycle,
            "run_mandatory_recovery_sweep",
            new=AsyncMock(side_effect=startup_failure),
        ),
        patch.object(lifecycle, "cleanup_services", new=AsyncMock(return_value=())),
    ):
        with pytest.raises(RuntimeError, match="recovery failed"):
            async with lifecycle.lifespan(app):
                pass

    assert app.state.startup_report_transport_state.primary == report


class _TrackedAsyncClient(httpx2.AsyncClient):
    def __init__(self) -> None:
        super().__init__()
        self.close_calls = 0

    async def aclose(self) -> None:
        self.close_calls += 1
        await super().aclose()


@pytest.mark.asyncio
async def test_startup_failure_closes_openai_transport_once(app: FastAPI) -> None:
    openai_http_client = _TrackedAsyncClient()

    async def initialize_then_fail(target_app: FastAPI) -> None:
        target_app.state.openai_http_client = openai_http_client
        raise RuntimeError("startup failed after transport creation")

    with (
        patch("filomesa.infrastructure.server.lifecycle.setup_logging"),
        patch("filomesa.infrastructure.server.lifecycle.get_logger"),
        patch.object(lifecycle, "_initialize_services", new=initialize_then_fail),
        patch("filomesa.infrastructure.server.lifecycle.stop_maintenance_scheduler", new=AsyncMock()),
        patch("filomesa.infrastructure.server.lifecycle.stop_background_task_supervisor", new=AsyncMock()),
        patch("filomesa.infrastructure.server.media_runtime.close_media_runtime_transformers"),
    ):
        with pytest.raises(RuntimeError, match="Backend startup failed"):
            async with lifecycle.lifespan(app):
                pass

    assert openai_http_client.close_calls == 1
    assert openai_http_client.is_closed
