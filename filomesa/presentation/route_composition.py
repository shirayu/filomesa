"""Closed application route composition and runtime path-space ownership."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute
from starlette.routing import BaseRoute, Host, Route

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.route_composition_contract import (
    CompositionManifest,
    ContainerKind,
    EffectiveRouteSpec,
    HostCompositionSpec,
    HttpMethod,
    MountCompositionSpec,
    RouterCompositionSpec,
    RouteRegistrationId,
)
from filomesa.presentation.route_matcher import (
    build_path_matcher,
    build_template_matcher,
    compose_path_matcher,
    matcher_domains_overlap,
    prefixed_path,
)
from filomesa.presentation.runtime_contract import RUNTIME_ENDPOINT_INVENTORY, RuntimeMethod
from filomesa.presentation.runtime_route_registration import (
    collect_runtime_route_contracts,
    registration_for_route,
)
from filomesa.presentation.runtime_route_validation import validate_runtime_dependency_paths


def _route_specs(
    routes: Iterable[BaseRoute],
    registration_id: RouteRegistrationId,
    container_kind: ContainerKind,
    *,
    prefix: str = "",
    host: str | None = None,
) -> tuple[EffectiveRouteSpec, ...]:
    specs: list[EffectiveRouteSpec] = []
    for route in routes:
        if type(route) is not APIRoute:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                f"custom or non-API route is unsupported in router composition: {type(route).__name__}",
            )
        path = prefixed_path(prefix, route.path)
        registration = registration_for_route(route)
        specs.append(
            EffectiveRouteSpec(
                registration_id=registration_id,
                container_kind=container_kind,
                methods=tuple(HttpMethod(method) for method in sorted(route.methods or ())),
                matcher=build_path_matcher(path, route.param_convertors),
                endpoint_name=route.name,
                endpoint_module=route.endpoint.__module__,
                runtime_endpoint_id=registration.endpoint_id if registration is not None else None,
                host=host,
            )
        )
    return tuple(specs)


def _framework_route_spec(route: BaseRoute) -> EffectiveRouteSpec:
    if type(route) is not Route:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR, f"unknown framework route is unsupported: {type(route).__name__}"
        )
    return EffectiveRouteSpec(
        registration_id=RouteRegistrationId.FRAMEWORK,
        container_kind=ContainerKind.FRAMEWORK,
        methods=tuple(HttpMethod(method) for method in sorted(route.methods or ())),
        matcher=build_path_matcher(route.path, route.param_convertors),
        endpoint_name=route.name,
        endpoint_module=route.endpoint.__module__,
    )


_RUNTIME_MATCHERS = tuple(
    (contract.method.value, build_template_matcher(contract.path_template)) for contract in RUNTIME_ENDPOINT_INVENTORY
)


def _runtime_intersections(spec: EffectiveRouteSpec) -> tuple[tuple[str, str], ...]:
    return tuple(
        (method, matcher.path_template)
        for method in spec.methods
        for runtime_method, matcher in _RUNTIME_MATCHERS
        if method == runtime_method and matcher_domains_overlap(spec.matcher, matcher)
    )


def _validate_runtime_admission(spec: EffectiveRouteSpec) -> None:
    if spec.runtime_endpoint_id is None:
        if spec.host is None and _runtime_intersections(spec):
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                f"route {spec.registration_id.value}:{spec.matcher.path_template} intersects runtime domain",
            )
        return
    expected = tuple(
        contract for contract in RUNTIME_ENDPOINT_INVENTORY if contract.endpoint_id == spec.runtime_endpoint_id
    )
    actual_identities = {(method, spec.matcher.path_template) for method in spec.methods}
    expected_identities = {(contract.method.value, contract.path_template) for contract in expected}
    if not expected or actual_identities != expected_identities:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            f"runtime route {spec.runtime_endpoint_id} does not match its inventory identity",
        )


def _runtime_specs_overlap(left: EffectiveRouteSpec, right: EffectiveRouteSpec) -> bool:
    return (
        not set(left.methods).isdisjoint(right.methods)
        and bool(left.runtime_endpoint_id or right.runtime_endpoint_id)
        and matcher_domains_overlap(left.matcher, right.matcher)
    )


def _reject_runtime_overlaps(
    specs: tuple[EffectiveRouteSpec, ...],
    existing_specs: Iterable[EffectiveRouteSpec],
) -> None:
    for spec in specs:
        for existing in existing_specs:
            if _runtime_specs_overlap(spec, existing):
                raise AppException(
                    ServerErrorCode.CONFIGURATION_ERROR,
                    f"runtime route matcher domains overlap: "
                    f"{existing.matcher.path_template}, {spec.matcher.path_template}",
                )
    for index, spec in enumerate(specs):
        for other in specs[index + 1 :]:
            if _runtime_specs_overlap(spec, other):
                raise AppException(
                    ServerErrorCode.CONFIGURATION_ERROR,
                    f"runtime route matcher domains overlap: "
                    f"{spec.matcher.path_template}, {other.matcher.path_template}",
                )


class ApplicationRouteComposer:
    """The only production path for adding dispatch entries to an application."""

    def __init__(self, app: FastAPI) -> None:
        self._app = app
        self._sealed = False
        self._manifest: list[EffectiveRouteSpec] = [_framework_route_spec(route) for route in app.router.routes]
        self._validate_new_specs(tuple(self._manifest))

    @property
    def manifest(self) -> CompositionManifest:
        return CompositionManifest(routes=tuple(self._manifest))

    def include_router(self, spec: RouterCompositionSpec) -> None:
        self._require_open()
        route_specs = _route_specs(
            spec.router.routes,
            spec.registration_id,
            ContainerKind.ROUTER,
        )
        self._validate_new_specs(route_specs)
        validate_runtime_dependency_paths(spec.router.routes)
        self._app.include_router(spec.router)
        self._manifest.extend(route_specs)

    def add_api_route(
        self,
        path: str,
        endpoint: Callable[..., Any],
        *,
        methods: list[str],
        registration_id: RouteRegistrationId = RouteRegistrationId.STATIC_FILES,
        **route_options: Any,
    ) -> None:
        self._require_open()
        probe = APIRoute(path, endpoint, methods=methods, **route_options)
        route_specs = _route_specs((probe,), registration_id, ContainerKind.DIRECT_ROUTE)
        self._validate_new_specs(route_specs)
        self._app.add_api_route(path, endpoint, methods=methods, **route_options)
        self._manifest.extend(route_specs)

    def mount(self, spec: MountCompositionSpec) -> None:
        self._require_open()
        if spec.routes is None:
            opaque_matcher = compose_path_matcher(
                spec.path,
                build_template_matcher("/{opaque:path}"),
            )
            opaque = EffectiveRouteSpec(
                registration_id=spec.registration_id,
                container_kind=ContainerKind.MOUNT,
                methods=tuple(HttpMethod(method.value) for method in RuntimeMethod),
                matcher=opaque_matcher,
                endpoint_name="opaque-asgi",
                endpoint_module=type(spec.app).__module__,
            )
            route_specs = (opaque,)
        else:
            route_specs = tuple(
                route.model_copy(
                    update={
                        "registration_id": spec.registration_id,
                        "container_kind": ContainerKind.MOUNT,
                        "matcher": compose_path_matcher(spec.path, route.matcher),
                    }
                )
                for route in spec.routes
            )
        self._validate_new_specs(route_specs)
        self._app.mount(spec.path, spec.app)
        self._manifest.extend(route_specs)

    def host(self, spec: HostCompositionSpec) -> None:
        self._require_open()
        if "{" in spec.host or "}" in spec.host:
            raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "parameterized Host composition is unsupported")
        if spec.routes is None:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                "opaque Host composition cannot prove runtime-domain non-intersection",
            )
        route_specs = tuple(
            route.model_copy(
                update={
                    "registration_id": spec.registration_id,
                    "container_kind": ContainerKind.HOST,
                    "host": spec.host,
                }
            )
            for route in spec.routes
        )
        self._validate_new_specs(route_specs)
        self._app.router.routes.append(Host(spec.host, app=spec.app))
        self._manifest.extend(route_specs)

    def seal(self) -> CompositionManifest:
        self._require_open()
        routers = self._registered_routers()
        if not routers:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                "no registered routers found; FastAPI include_router internals may have changed",
            )
        for router in routers:
            validate_runtime_dependency_paths(router.routes)
        actual_runtime = {
            contract.model_dump_json()
            for router in routers
            for contract in collect_runtime_route_contracts(
                route for route in router.routes if isinstance(route, APIRoute)
            )
        }
        expected_runtime = {contract.model_dump_json() for contract in RUNTIME_ENDPOINT_INVENTORY}
        if actual_runtime != expected_runtime or len(actual_runtime) != len(RUNTIME_ENDPOINT_INVENTORY):
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR, "composed runtime routes do not match the endpoint inventory"
            )
        self._sealed = True
        self._app.router.routes = tuple(  # pyright: ignore[reportAttributeAccessIssue]  # Reason: seal as immutable.
            self._app.router.routes
        )
        manifest = self.manifest
        self._app.state.route_composition_manifest = manifest
        self._app.state.route_composition_sealed = True
        return manifest

    def _registered_routers(self) -> Sequence[APIRouter]:
        routers: list[APIRouter] = []
        for route in self._app.router.routes:
            original_router = getattr(route, "original_router", None)
            if isinstance(original_router, APIRouter):
                routers.append(original_router)
        return tuple(routers)

    def _validate_new_specs(self, specs: tuple[EffectiveRouteSpec, ...]) -> None:
        for spec in specs:
            _validate_runtime_admission(spec)
        _reject_runtime_overlaps(specs, self._manifest)

    def _require_open(self) -> None:
        if self._sealed:
            raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "application route composition is sealed")
