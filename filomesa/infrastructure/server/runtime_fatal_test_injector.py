"""Test-only runtime-resource fatal injection hook.

Real-subprocess integration tests (real-subprocess-resource-exit) need a way to trigger a runtime fatal
handoff from *outside* the process without exercising the full chat/provider/DB
streaming path that is the actual fatal producer (owned by cleanup-product-runtime-fatal-producer/5g). Rather than
adding a new production HTTP route (which would need Public runtime contract version
fence / route inventory registration for a path with no product purpose), this module
schedules a one-shot in-process call into the same
`RuntimeResourceSupervisorInterface.emit_runtime_resource_fatal` producer contract that
fallback-runtime-fatal-handoff's consumer already accepts, gated by an environment variable that is unset
in every real deployment.

This module owns only "did the environment ask for an injected fatal, and if so hand
it to the existing producer contract once, after startup"; it does not reimplement or
duplicate the consumer/cleanup logic itself.
"""

from __future__ import annotations

import asyncio
import os

from fastapi import FastAPI

from filomesa.infrastructure.async_task_observer import ensure_observed_future

_ENV_VAR = "FILOMESA_TEST_INJECT_RUNTIME_FATAL_AFTER_SECONDS"
_TEST_CAUSE = "test-injected-runtime-fatal"


def maybe_schedule_runtime_fatal_injection(app: FastAPI) -> None:
    """Schedule a one-shot runtime-resource fatal if the test-only env var is set.

    No-op unless `FILOMESA_TEST_INJECT_RUNTIME_FATAL_AFTER_SECONDS` is set to a
    non-negative float. Intended for real-subprocess tests only.
    """
    raw_delay = os.getenv(_ENV_VAR)
    if raw_delay is None:
        return
    delay_seconds = float(raw_delay)

    async def _inject_after_delay() -> None:
        from filomesa.infrastructure.server.runtime_resource_supervisor import (
            AppStateRuntimeResourceSupervisor,
        )

        await asyncio.sleep(delay_seconds)
        AppStateRuntimeResourceSupervisor(app.state).emit_runtime_resource_fatal(cause=_TEST_CAUSE)

    app.state.runtime_fatal_test_injection_task = ensure_observed_future(_inject_after_delay())
