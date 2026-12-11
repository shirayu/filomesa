"""Mandatory startup recovery sweep trigger, independent of optional maintenance."""

from fastapi import FastAPI

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException


async def run_mandatory_recovery_sweep(app: FastAPI) -> None:
    """Expire stale durable actions before startup can succeed.

    Independent of `app.state.settings.maintenance`: this always runs when the
    optional maintenance scheduler is enabled. The runner itself is composed in
    the presentation layer and injected onto `app.state`, so infrastructure
    never imports presentation or usecase code directly. A missing runner is a
    startup contract failure, not a no-op.
    """
    sweep_runner = getattr(app.state, "recovery_sweep_runner", None)
    if sweep_runner is None:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "Mandatory recovery sweep runner is not configured")
    await sweep_runner(app)
