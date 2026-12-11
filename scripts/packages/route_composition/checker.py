"""Backstop direct production route-composition bypasses."""

from __future__ import annotations

import ast
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from scripts.packages.ast_utils import attribute_path as _attribute_path

_CANONICAL_COMPOSER = Path("filomesa/presentation/route_composition.py")
_RUNTIME_REGISTRATION = Path("filomesa/presentation/runtime_route_registration.py")
_ROUTER_REGISTRY = Path("filomesa/presentation/router_registry.py")
_SETUP_APP_FACTORY = Path("filomesa/presentation/setup_server/app_factory.py")
_SETUP_STATIC = Path("filomesa/presentation/setup_server/static.py")
_PHASE_GATEWAY = Path("filomesa/presentation/phase_gateway.py")
_DIRECT_ROUTE_METHODS = frozenset({"add_api_route", "include_router", "mount"})
_ROUTE_LIST_MUTATIONS = frozenset({"append", "extend", "insert", "remove", "pop", "clear"})


class RouteCompositionIssue(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: Path
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def _allowed_call(path: Path, attribute_path: tuple[str, ...]) -> bool:
    method = attribute_path[-1]
    if path == _CANONICAL_COMPOSER:
        return True
    if path == _RUNTIME_REGISTRATION and method == "add_api_route":
        return True
    if path == _ROUTER_REGISTRY and attribute_path == ("composer", "include_router"):
        return True
    # The setup-only server is a deliberately separate, minimal composition root
    # (see Task 01-02): it never shares dispatch surface, RUNTIME_ENDPOINT_INVENTORY,
    # or ApplicationRouteComposer sealing with the normal application.
    if path == _SETUP_APP_FACTORY and method in _DIRECT_ROUTE_METHODS:
        return True
    # The host-facing phase gateway is a deliberately separate composition root:
    # it has no application runtime inventory and only dispatches to setup/app
    # upstreams before the normal application starts.
    if path == _PHASE_GATEWAY and method in _DIRECT_ROUTE_METHODS:
        return True
    return path == _SETUP_STATIC and method == "mount"


def check_source(path: Path, source: str) -> list[RouteCompositionIssue]:
    tree = ast.parse(source, filename=str(path))
    issues: list[RouteCompositionIssue] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            attribute_path = _attribute_path(node.func)
            if not attribute_path:
                continue
            method = attribute_path[-1]
            direct_route_call = method in _DIRECT_ROUTE_METHODS
            route_list_mutation = method in _ROUTE_LIST_MUTATIONS and attribute_path[-3:-1] == ("router", "routes")
            if (direct_route_call or route_list_mutation) and not _allowed_call(path, attribute_path):
                issues.append(
                    RouteCompositionIssue(
                        path=path,
                        line=node.lineno,
                        message="production route registration must use ApplicationRouteComposer",
                    )
                )
        if isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(_attribute_path(target)[-2:] == ("router", "routes") for target in targets):
                if path != _CANONICAL_COMPOSER:
                    issues.append(
                        RouteCompositionIssue(
                            path=path,
                            line=node.lineno,
                            message="production route collections are owned by ApplicationRouteComposer",
                        )
                    )
    return issues


def run_check(root: Path) -> list[RouteCompositionIssue]:
    issues: list[RouteCompositionIssue] = []
    for source_path in sorted((root / "filomesa").rglob("*.py")):
        relative_path = source_path.relative_to(root)
        issues.extend(check_source(relative_path, source_path.read_text(encoding="utf-8")))
    return issues
