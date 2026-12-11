"""Additional focused coverage split from the sibling contract test module."""

import pytest
from fastapi import FastAPI

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeEndpointId
from filomesa.presentation.route_composition import (
    ApplicationRouteComposer,
    ContainerKind,
    HostCompositionSpec,
    RouterCompositionSpec,
    RouteRegistrationId,
)
from filomesa.presentation.router_registry import register_all_routers
from tests.unit.presentation.test_route_composition import _router


def test_framework_route_inventory_rejects_unknown_route_type() -> None:
    from starlette.datastructures import URLPath
    from starlette.routing import BaseRoute, Match
    from starlette.types import Scope

    class UnknownFrameworkRoute(BaseRoute):
        def matches(self, scope: Scope) -> tuple[Match, Scope]:
            return (Match.NONE, {})

        def url_path_for(self, name: str, /, **path_params: object) -> URLPath:
            del path_params  # required by BaseRoute interface, not used in this test stub
            raise RuntimeError(name)

        async def handle(self, scope: object, receive: object, send: object) -> None:
            del scope, receive, send

    app = FastAPI(docs_url=None, redoc_url=None)
    app.router.routes.append(UnknownFrameworkRoute())

    with pytest.raises(AppException, match="unknown framework route"):
        ApplicationRouteComposer(app)


def test_route_composition_rejects_runtime_inventory_identity_mismatch() -> None:
    from filomesa.presentation.route_composition import _validate_runtime_admission
    from filomesa.presentation.route_composition_contract import EffectiveRouteSpec, HttpMethod
    from filomesa.presentation.route_matcher import build_template_matcher

    spec = EffectiveRouteSpec(
        registration_id=RouteRegistrationId.CHAT_MESSAGES,
        container_kind=ContainerKind.ROUTER,
        methods=(HttpMethod.GET,),
        matcher=build_template_matcher("/api/not-the-session-create-route"),
        endpoint_name="wrong_runtime_route",
        endpoint_module=__name__,
        runtime_endpoint_id=RuntimeEndpointId.SESSION_CREATE,
    )

    with pytest.raises(AppException, match="does not match its inventory identity"):
        _validate_runtime_admission(spec)


def test_route_composition_rejects_runtime_overlap_against_existing_and_new_specs() -> None:
    from filomesa.presentation.route_composition import _reject_runtime_overlaps
    from filomesa.presentation.route_composition_contract import EffectiveRouteSpec, HttpMethod
    from filomesa.presentation.route_matcher import build_template_matcher

    first = EffectiveRouteSpec(
        registration_id=RouteRegistrationId.CHAT_MESSAGES,
        container_kind=ContainerKind.ROUTER,
        methods=(HttpMethod.POST,),
        matcher=build_template_matcher("/api/sessions/{session_id}/messages"),
        endpoint_name="first",
        endpoint_module=__name__,
        runtime_endpoint_id=RuntimeEndpointId.STREAM_OPEN,
    )
    second = first.model_copy(update={"endpoint_name": "second"})

    with pytest.raises(AppException, match="matcher domains overlap"):
        _reject_runtime_overlaps((second,), (first,))

    with pytest.raises(AppException, match="matcher domains overlap"):
        _reject_runtime_overlaps((first, second), ())


def test_host_rejects_parameterized_host_before_route_enumeration() -> None:
    child = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    child_composer = ApplicationRouteComposer(child)
    child_composer.include_router(
        RouterCompositionSpec(registration_id=RouteRegistrationId.STATIC_FILES, router=_router("/assets", ["GET"]))
    )

    with pytest.raises(AppException, match="parameterized Host"):
        ApplicationRouteComposer(FastAPI(docs_url=None, redoc_url=None)).host(
            HostCompositionSpec(
                registration_id=RouteRegistrationId.STATIC_FILES,
                host="{tenant}.example.test",
                app=child,
                routes=child_composer.manifest.routes,
            )
        )


def test_seal_rejects_runtime_inventory_drift(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.presentation.route_composition as route_composition

    app = FastAPI(docs_url=None, redoc_url=None)
    composer = register_all_routers(app)
    monkeypatch.setattr(route_composition, "RUNTIME_ENDPOINT_INVENTORY", ())

    with pytest.raises(AppException, match="composed runtime routes do not match"):
        composer.seal()


def test_path_segment_and_convertor_closed_shapes_cover_negative_fallback() -> None:

    from filomesa.presentation.route_matcher import PathConvertorKind, PathSegmentSpec, _literal_matches

    with pytest.raises(ValueError, match="exactly one literal"):
        PathSegmentSpec(literal="literal", parameter="id", convertor=PathConvertorKind.UUID)

    assert _literal_matches("unknown", "anything") is False  # pyright: ignore[reportArgumentType] - invalid vocabulary regression
