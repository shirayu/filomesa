"""Minimal setup-only application factory.

Composes exactly setup status, setup completion, setup static assets (when
present), and a liveness probe. No provisioning credential, no normal
application router, no admin/auth/chat/provider surface, and no docs
endpoints are registered here.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI

from filomesa.infrastructure.error_context import ErrorContextMiddleware
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.setup_server.lifecycle import setup_server_lifespan
from filomesa.presentation.setup_server.liveness import router as setup_liveness_router
from filomesa.presentation.setup_server.router import router as setup_router
from filomesa.presentation.setup_server.static import mount_setup_static_assets

SETUP_APP_TITLE = "filomesa setup"


def create_setup_app(*, database_url: str, static_dir: Path | None = None) -> FastAPI:
    """Create the setup-only FastAPI app bound to a runtime-only database URL."""
    app = FastAPI(
        title=SETUP_APP_TITLE,
        docs_url=None,
        redoc_url=None,
        lifespan=setup_server_lifespan,
    )
    app.state.setup_database_url = database_url
    app.add_middleware(ErrorContextMiddleware)
    add_exception_handlers(app)
    app.include_router(setup_router)
    app.include_router(setup_liveness_router)
    if static_dir is not None:
        mount_setup_static_assets(app, static_dir)
    return app


__all__ = ["SETUP_APP_TITLE", "create_setup_app"]
