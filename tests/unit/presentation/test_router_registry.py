"""Tests for router registry."""

from __future__ import annotations

from fastapi import FastAPI

from filomesa.presentation import router_registry
from filomesa.presentation.route_composition import RouteRegistrationId


def test_register_all_routers_composes_every_declared_router() -> None:
    app = FastAPI(docs_url=None, redoc_url=None)

    composer = router_registry.register_all_routers(app)

    expected_ids = {spec.registration_id for spec in router_registry.APPLICATION_ROUTER_SPECS}
    actual_ids = {
        route.registration_id
        for route in composer.manifest.routes
        if route.registration_id != RouteRegistrationId.FRAMEWORK
    }
    assert actual_ids == expected_ids
    assert len(app.router.routes) == len(router_registry.APPLICATION_ROUTER_SPECS) + 1
    assert len(app.user_middleware) == 1
