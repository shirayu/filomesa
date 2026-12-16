"""Contract tests for closed application route composition."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI, Request
from fastapi.routing import APIRoute
from starlette.convertors import Convertor, register_url_convertor

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeEndpointId
from filomesa.presentation.app_factory import create_schema_app
from filomesa.presentation.route_composition import (
    ApplicationRouteComposer,
    ContainerKind,
    HostCompositionSpec,
    MountCompositionSpec,
    RouterCompositionSpec,
    RouteRegistrationId,
)
from filomesa.presentation.router_registry import register_all_routers
from filomesa.presentation.runtime_contract import RUNTIME_ENDPOINT_INVENTORY
from filomesa.presentation.runtime_route_registration import (
    RUNTIME_WRITE_DEPENDENCY_CONTRACTS,
    RuntimeAPIRouter,
    inventory_contracts,
    registration_for_route,
    require_public_runtime_write_registration,
)

COMPOSITION_FIXTURE = Path("tests/fixtures/runtime-route-composition.json")


async def _opaque_app(scope: object, receive: object, send: object) -> None:
    del scope, receive, send


def _router(path: str, methods: list[str]) -> APIRouter:
    router = APIRouter()

    async def endpoint() -> None:
        return None

    router.add_api_route(path, endpoint, methods=methods)
    return router


def test_production_manifest_matches_independent_composition_fixture() -> None:
    fixture = json.loads(COMPOSITION_FIXTURE.read_text(encoding="utf-8"))
    app = create_schema_app()
    rows = [route.model_dump(mode="json") for route in app.state.route_composition_manifest.routes]
    manifest_digest = hashlib.sha256(
        json.dumps(rows, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()
    dependency_contracts = {
        endpoint_id.value: contract.model_dump(mode="json")
        for endpoint_id, contract in RUNTIME_WRITE_DEPENDENCY_CONTRACTS.items()
    }

    assert len(rows) == fixture["route_count"]
    version_info_route = next(row for row in rows if row["endpoint_name"] == "get_version_info")
    assert version_info_route["registration_id"] == fixture["version_info_route"]["registration_id"]
    assert version_info_route["matcher"]["path_template"] == fixture["version_info_route"]["path"]
    assert version_info_route["methods"] == fixture["version_info_route"]["methods"]
    assert (
        dict(sorted(Counter(route["registration_id"] for route in rows).items()))
        == fixture["registration_route_counts"]
    )
    temporary_import_route = next(row for row in rows if row["endpoint_name"] == "import_chat_session_zip_temporary")
    assert temporary_import_route["registration_id"] == fixture["temporary_zip_import_route"]["registration_id"]
    assert temporary_import_route["matcher"]["path_template"] == fixture["temporary_zip_import_route"]["path"]
    assert temporary_import_route["methods"] == fixture["temporary_zip_import_route"]["methods"]
    assert temporary_import_route["runtime_endpoint_id"] == fixture["temporary_zip_import_route"]["runtime_endpoint_id"]
    assert manifest_digest == fixture["ordered_manifest_digest"]
    assert dependency_contracts == fixture["runtime_write_dependency_contracts"]


def test_old_session_history_route_is_not_registered() -> None:
    app = create_schema_app()
    paths = app.openapi()["paths"]

    assert "get" not in paths["/api/sessions/{session_id}"]
    assert "/api/sessions/{session_id}/export" in paths
    assert "/api/sessions/{session_id}/runtime/history" in paths


def test_portable_export_openapi_has_transfer_contract_only() -> None:
    app = create_schema_app()
    operation = app.openapi()["paths"]["/api/sessions/{session_id}/export"]["get"]
    query_names = {parameter["name"] for parameter in operation["parameters"] if parameter.get("in") == "query"}

    assert query_names == {"offset", "limit", "order", "format", "active_message_id"}
    assert "409" in operation["responses"]


@pytest.mark.parametrize(
    ("path", "methods"),
    [
        ("/safe", ["GET"]),
        ("/safe", ["GET", "POST"]),
        ("/api/sessions/{other}", ["DELETE"]),
        ("/api/sessions/specific", ["DELETE"]),
        ("/api/{rest:path}", ["POST"]),
    ],
)
def test_router_admission_uses_closed_runtime_matcher_domain(path: str, methods: list[str]) -> None:
    composer = ApplicationRouteComposer(FastAPI(docs_url=None, redoc_url=None))
    spec = RouterCompositionSpec(registration_id=RouteRegistrationId.STATIC_FILES, router=_router(path, methods))
    intersects_runtime = path.startswith("/api/") and methods != ["GET"]

    if intersects_runtime:
        with pytest.raises(AppException, match="intersects runtime domain"):
            composer.include_router(spec)
    else:
        composer.include_router(spec)


def test_opaque_mount_requires_provable_non_intersection() -> None:
    composer = ApplicationRouteComposer(FastAPI(docs_url=None, redoc_url=None))

    composer.mount(
        MountCompositionSpec(
            registration_id=RouteRegistrationId.STATIC_FILES,
            path="/assets",
            app=_opaque_app,
        )
    )

    with pytest.raises(AppException, match="intersects runtime domain"):
        composer.mount(
            MountCompositionSpec(
                registration_id=RouteRegistrationId.STATIC_FILES,
                path="/api/sessions",
                app=_opaque_app,
            )
        )


def test_mount_prefixes_are_preserved_across_multiple_levels() -> None:
    child = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    child_composer = ApplicationRouteComposer(child)
    child_composer.include_router(
        RouterCompositionSpec(
            registration_id=RouteRegistrationId.STATIC_FILES,
            router=_router("/reports/{report_id}", ["GET"]),
        )
    )
    middle = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    middle_composer = ApplicationRouteComposer(middle)
    middle_composer.mount(
        MountCompositionSpec(
            registration_id=RouteRegistrationId.STATIC_FILES,
            path="/tenants/{tenant_id:int}",
            app=child,
            routes=child_composer.manifest.routes,
        )
    )
    root = FastAPI(docs_url=None, redoc_url=None)
    root_composer = ApplicationRouteComposer(root)

    root_composer.mount(
        MountCompositionSpec(
            registration_id=RouteRegistrationId.STATIC_FILES,
            path="/v1",
            app=middle,
            routes=middle_composer.manifest.routes,
        )
    )

    mounted = root_composer.manifest.routes[-1]
    assert mounted.container_kind == ContainerKind.MOUNT
    assert mounted.matcher.path_template == "/v1/tenants/{tenant_id}/reports/{report_id}"


def test_host_rejects_opaque_app_and_accepts_enumerated_safe_routes() -> None:
    parent = ApplicationRouteComposer(FastAPI(docs_url=None, redoc_url=None))
    with pytest.raises(AppException, match="opaque Host"):
        parent.host(
            HostCompositionSpec(
                registration_id=RouteRegistrationId.STATIC_FILES,
                host="static.example.test",
                app=_opaque_app,
            )
        )

    child = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    child_composer = ApplicationRouteComposer(child)
    child_composer.include_router(
        RouterCompositionSpec(registration_id=RouteRegistrationId.STATIC_FILES, router=_router("/assets", ["GET"]))
    )
    parent.host(
        HostCompositionSpec(
            registration_id=RouteRegistrationId.STATIC_FILES,
            host="static.example.test",
            app=child,
            routes=child_composer.manifest.routes,
        )
    )
    assert parent.manifest.routes[-1].host == "static.example.test"


def test_custom_route_class_is_rejected() -> None:
    class CustomRoute(APIRoute):
        pass

    router = APIRouter(route_class=CustomRoute)

    @router.get("/safe")
    async def custom_route() -> None:
        return None

    _ = custom_route
    composer = ApplicationRouteComposer(FastAPI(docs_url=None, redoc_url=None))
    with pytest.raises(AppException, match="custom or non-API route"):
        composer.include_router(RouterCompositionSpec(registration_id=RouteRegistrationId.STATIC_FILES, router=router))


def test_custom_path_convertor_is_rejected() -> None:
    class TokenConvertor(Convertor[str]):
        regex = "[a-z]+"

        def convert(self, value: str) -> str:
            return value

        def to_string(self, value: str) -> str:
            return value

    register_url_convertor("composition_token", TokenConvertor())
    composer = ApplicationRouteComposer(FastAPI(docs_url=None, redoc_url=None))
    with pytest.raises(AppException, match="unknown path convertor"):
        composer.include_router(
            RouterCompositionSpec(
                registration_id=RouteRegistrationId.STATIC_FILES,
                router=_router("/safe/{token:composition_token}", ["GET"]),
            )
        )


def test_seal_blocks_composer_and_direct_application_mutation() -> None:
    app = FastAPI(docs_url=None, redoc_url=None)
    composer = register_all_routers(app)
    composer.seal()

    with pytest.raises(AppException, match="sealed"):
        composer.include_router(
            RouterCompositionSpec(registration_id=RouteRegistrationId.STATIC_FILES, router=_router("/safe", ["GET"]))
        )
    with pytest.raises(AttributeError):
        app.add_api_route("/direct", lambda: None, methods=["GET"])
    with pytest.raises(AttributeError):
        app.include_router(_router("/included", ["GET"]))
    with pytest.raises(AttributeError):
        app.mount("/mounted", _opaque_app)
    with pytest.raises(AttributeError):
        app.router.routes.append(object())  # pyright: ignore[reportArgumentType]  # proves routes list itself is sealed


def test_runtime_dependency_path_rejects_detached_canonical_subtree(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = create_schema_app()
    route = next(
        route
        for wrapper in app.router.routes
        for route in getattr(getattr(wrapper, "original_router", None), "routes", ())
        if isinstance(route, APIRoute)
        and registration_for_route(route) is not None
        and route.name == "save_chat_session"
    )
    usecase_dependency = next(dependency for dependency in route.dependant.dependencies if dependency.name == "usecase")
    detached = deepcopy(usecase_dependency)
    detached.name = None
    monkeypatch.setattr(usecase_dependency, "call", lambda: None)
    route.dependant.dependencies.append(detached)
    unsealed_app = FastAPI(docs_url=None, redoc_url=None)

    try:
        with pytest.raises(AppException, match="wrong dependency path"):
            ApplicationRouteComposer(unsealed_app).include_router(
                RouterCompositionSpec(
                    registration_id=RouteRegistrationId.CHAT_SESSION_MUTATIONS, router=route_for(route)
                )
            )
    finally:
        route.dependant.dependencies.pop()


def test_request_local_proof_binds_selected_inventory_route_method_and_path() -> None:
    app = create_schema_app()
    route = next(
        route
        for wrapper in app.router.routes
        for route in getattr(getattr(wrapper, "original_router", None), "routes", ())
        if isinstance(route, APIRoute)
        and registration_for_route(route) is not None
        and route.name == "save_chat_session"
    )
    request = Request({"type": "http", "method": "POST", "path": route.path, "headers": [], "route": route})

    proof = require_public_runtime_write_registration(request)

    assert proof.endpoint_id.value == "session-create"
    assert proof.method.value == "POST"
    assert proof.path_template == "/api/sessions"

    wrong_method = Request({"type": "http", "method": "DELETE", "path": route.path, "headers": [], "route": route})
    with pytest.raises(AppException, match="does not match inventory"):
        require_public_runtime_write_registration(wrong_method)


def test_request_local_runtime_write_proof_rejects_non_route_and_unregistered_route() -> None:
    non_route_request = Request({"type": "http", "method": "POST", "path": "/api/sessions", "headers": []})

    with pytest.raises(AppException, match="requires an APIRoute"):
        require_public_runtime_write_registration(non_route_request)

    router = APIRouter()

    @router.post("/api/sessions")
    async def unregistered_endpoint() -> None:
        return None

    _ = unregistered_endpoint
    route = next(route for route in router.routes if isinstance(route, APIRoute))
    unregistered_request = Request(
        {"type": "http", "method": "POST", "path": route.path, "headers": [], "route": route}
    )

    with pytest.raises(AppException, match="requires inventory registration"):
        require_public_runtime_write_registration(unregistered_request)


def test_runtime_router_rejects_duplicate_inventory_endpoint_registration() -> None:
    router = RuntimeAPIRouter(prefix="/api")

    @router.runtime_endpoint(RuntimeEndpointId.SESSION_CREATE)
    async def create_session() -> None:
        return None

    _ = create_session
    with pytest.raises(AppException, match="registered more than once"):
        router.runtime_endpoint(RuntimeEndpointId.SESSION_CREATE)

    with pytest.raises(AppException, match="registered more than once"):
        router.runtime_endpoint(RuntimeEndpointId.SESSION_IMPORT)(create_session)


def test_runtime_router_rejects_inventory_endpoint_outside_its_prefix() -> None:
    router = RuntimeAPIRouter(prefix="/internal")

    with pytest.raises(AppException, match="outside router prefix /internal"):
        router.runtime_endpoint(RuntimeEndpointId.SESSION_CREATE)


def test_runtime_router_rejects_missing_or_ambiguous_inventory_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import filomesa.presentation.runtime_route_registration as registration

    monkeypatch.setattr(registration, "RUNTIME_ENDPOINT_INVENTORY", ())
    with pytest.raises(AppException, match="absent from the inventory"):
        inventory_contracts(RuntimeEndpointId.SESSION_CREATE)

    first = next(
        contract for contract in RUNTIME_ENDPOINT_INVENTORY if contract.endpoint_id == RuntimeEndpointId.SESSION_CREATE
    )
    monkeypatch.setattr(
        registration,
        "RUNTIME_ENDPOINT_INVENTORY",
        (first, first.model_copy(update={"path_template": "/api/sessions-alias"})),
    )
    with pytest.raises(AppException, match="does not have one route identity"):
        RuntimeAPIRouter(prefix="/api").runtime_endpoint(RuntimeEndpointId.SESSION_CREATE)


def route_for(route: APIRoute) -> APIRouter:
    router = APIRouter()
    router.routes.append(route)
    return router


def test_integer_matcher_rejects_unicode_digits() -> None:
    """Regression: Arabic-Indic digits must not overlap an integer parameter."""
    from filomesa.presentation.route_matcher import PathConvertorKind, _literal_matches

    assert _literal_matches(PathConvertorKind.INTEGER, "123") is True
    assert _literal_matches(PathConvertorKind.INTEGER, "\u0663") is False
    assert _literal_matches(PathConvertorKind.INTEGER, "") is False


def test_path_convertor_matches_any_literal() -> None:
    from filomesa.presentation.route_matcher import PathConvertorKind, _literal_matches

    assert _literal_matches(PathConvertorKind.PATH, "") is True


@pytest.mark.parametrize(
    ("kind", "literal", "expected"),
    [
        ("float", "1.25", True),
        ("float", "1.", False),
        ("uuid", "123e4567-e89b-12d3-a456-426614174000", True),
        ("uuid", "not-a-uuid", False),
    ],
)
def test_closed_matcher_convertors_accept_only_their_public_domains(
    kind: str,
    literal: str,
    expected: bool,
) -> None:
    from filomesa.presentation.route_matcher import PathConvertorKind, _literal_matches

    assert _literal_matches(PathConvertorKind(kind), literal) is expected


@pytest.mark.parametrize(
    ("template", "path", "expected"),
    [
        ("/api/items/{item_id}", "/api/items/abc", True),
        ("/api/items/{item_id}", "/api/items/", False),
        ("/api/items/{item_id}", "/api/items/abc/extra", False),
        ("/api/items/{item_id}/history", "/api/items/abc/history", True),
        ("/api/items/{item_id}/history", "/api/items/abc/current", False),
        ("/api/items/{rest:path}", "/api/items/abc/extra", True),
        ("/api/items/{rest:path}", "/api/items/", False),
    ],
)
def test_path_matcher_matches_concrete_paths_without_regex(template: str, path: str, expected: bool) -> None:
    from filomesa.presentation.route_matcher import build_template_matcher, matcher_matches_path

    assert matcher_matches_path(build_template_matcher(template), path) is expected


@pytest.mark.parametrize(
    ("path_template", "path", "expected"),
    [
        ("/", "/", True),
        ("/", "/api", False),
    ],
)
def test_path_boundaries_match_root_template(path_template: str, path: str, expected: bool) -> None:
    from filomesa.presentation.route_matcher import _path_boundaries_match

    assert _path_boundaries_match(path_template, path) is expected


def test_parse_parameter_segment_rejects_empty_convertor_after_colon() -> None:
    """Regression: a trailing colon with no convertor name must not parse as a bare parameter."""
    from filomesa.presentation.route_matcher import _parse_parameter_segment

    assert _parse_parameter_segment("{item_id:}") is None
    assert _parse_parameter_segment("{item_id}") == "item_id"


def test_closed_matcher_rejects_mixed_segments_and_duplicate_mount_parameters() -> None:
    from filomesa.presentation.route_matcher import build_template_matcher, compose_path_matcher

    with pytest.raises(AppException, match="mixed or unknown"):
        build_template_matcher("/api/{session_id}-detail")
    with pytest.raises(AppException, match="reuse path parameters"):
        compose_path_matcher("/tenants/{tenant_id}", build_template_matcher("/reports/{tenant_id}"))


def test_seal_rejects_empty_router_registry() -> None:
    """Guard: seal fails with a diagnostic message when no routers are found."""
    app = FastAPI(docs_url=None, redoc_url=None)
    composer = ApplicationRouteComposer(app)

    with pytest.raises(AppException, match="no registered routers found"):
        composer.seal()


def test_host_scoped_route_is_not_rejected_for_runtime_shaped_path() -> None:
    """Host-matched routes are dispatch-disjoint from the default-host runtime domain."""
    from filomesa.presentation.route_composition_contract import EffectiveRouteSpec, HttpMethod
    from filomesa.presentation.route_matcher import build_template_matcher

    runtime_shaped = EffectiveRouteSpec(
        registration_id=RouteRegistrationId.STATIC_FILES,
        container_kind=ContainerKind.ROUTER,
        methods=(HttpMethod.POST,),
        matcher=build_template_matcher("/api/sessions/{session_id}/messages"),
        endpoint_name="internal_relay",
        endpoint_module="test_route_composition",
    )
    parent = ApplicationRouteComposer(FastAPI(docs_url=None, redoc_url=None))
    parent.host(
        HostCompositionSpec(
            registration_id=RouteRegistrationId.STATIC_FILES,
            host="internal.example.test",
            app=_opaque_app,
            routes=(runtime_shaped,),
        )
    )
    assert parent.manifest.routes[-1].host == "internal.example.test"
