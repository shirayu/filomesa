"""Runtime route dependency-path validation."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from importlib import import_module
from typing import Any

from fastapi.routing import APIRoute
from starlette.routing import BaseRoute

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.runtime_contract import RuntimeCapability
from filomesa.presentation.runtime_route_registration import (
    RUNTIME_WRITE_DEPENDENCY_CONTRACTS,
    RuntimeWriteDependencyContract,
    inventory_contracts,
    registration_for_route,
)

type DependencyEdge = tuple[Callable[..., Any], str | None, Callable[..., Any]]


def _dependency_edges(route: APIRoute) -> tuple[DependencyEdge, ...]:
    edges: list[DependencyEdge] = []

    def visit(parent: Any) -> None:
        parent_call = getattr(parent, "call", None)
        if not callable(parent_call):
            return
        for dependency in getattr(parent, "dependencies", ()):
            dependency_call = getattr(dependency, "call", None)
            if callable(dependency_call):
                edges.append((parent_call, getattr(dependency, "name", None), dependency_call))
            visit(dependency)

    visit(route.dependant)
    return tuple(edges)


def _expected_edges(
    route: APIRoute,
    contract: RuntimeWriteDependencyContract,
    provider: Callable[..., Any],
) -> tuple[DependencyEdge, DependencyEdge]:
    consumer = getattr(import_module(contract.consumer_module), contract.consumer_name, None)
    if not callable(consumer):
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR, f"runtime-write route {route.name} has an unknown dependency consumer"
        )
    return (
        (route.endpoint, contract.handler_parameter, consumer),
        (consumer, contract.consumer_parameter, provider),
    )


def _validate_runtime_route(
    route: APIRoute,
    edges: tuple[DependencyEdge, ...],
    provider: Callable[..., Any],
) -> None:
    registration = registration_for_route(route)
    provider_edges = tuple(edge for edge in edges if edge[2] is provider)
    if registration is None:
        if provider_edges:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                f"non-runtime route {route.name} uses the public runtime-write provider",
            )
        return
    capabilities = {contract.capability for contract in inventory_contracts(registration.endpoint_id)}
    dependency_contract = RUNTIME_WRITE_DEPENDENCY_CONTRACTS.get(registration.endpoint_id)
    if capabilities != {RuntimeCapability.WRITE}:
        if dependency_contract is not None or provider_edges:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR, f"runtime-read route {route.name} declares runtime-write authority"
            )
        return
    if dependency_contract is None:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR, f"runtime-write route {route.name} has no dependency contract"
        )
    handler_edge, provider_edge = _expected_edges(route, dependency_contract, provider)
    if edges.count(handler_edge) != 1 or edges.count(provider_edge) != 1 or provider_edges != (provider_edge,):
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR, f"runtime-write route {route.name} has the wrong dependency path"
        )


def validate_runtime_dependency_paths(routes: Iterable[BaseRoute]) -> None:
    from filomesa.presentation.dependencies.infrastructure_dependencies import (
        get_public_runtime_write_unit_of_work,
    )

    for route in routes:
        if isinstance(route, APIRoute):
            _validate_runtime_route(
                route,
                _dependency_edges(route),
                get_public_runtime_write_unit_of_work,
            )
