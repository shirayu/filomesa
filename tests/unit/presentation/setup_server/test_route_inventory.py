"""Closed route inventory for the setup-only server.

Independent oracle: this fixed literal set is the acceptance criterion the
setup app factory must match, not a recomputation of its composition logic.
"""

from __future__ import annotations

from filomesa.presentation.setup_server.app_factory import create_setup_app

_EXPECTED_ROUTE_METHOD_PAIRS = frozenset(
    {
        ("/setup/status", "GET"),
        ("/setup/complete", "POST"),
        ("/health", "GET"),
    }
)


def _route_method_pairs() -> set[tuple[str, str]]:
    app = create_setup_app(database_url="postgresql+asyncpg://schema.invalid/schema")
    schema = app.openapi()
    pairs: set[tuple[str, str]] = set()
    for path, operations in schema["paths"].items():
        for method in operations:
            pairs.add((path, method.upper()))
    return pairs


def test_setup_app_exposes_exactly_the_setup_and_liveness_surface() -> None:
    assert _route_method_pairs() == _EXPECTED_ROUTE_METHOD_PAIRS


def test_setup_app_never_registers_admin_auth_chat_or_provider_routes() -> None:
    forbidden_fragments = ("/admin", "/auth", "/chat", "/providers", "/api-keys", "/media", "/docs")
    for path, _method in _route_method_pairs():
        assert not any(fragment in path for fragment in forbidden_fragments), path


def test_setup_app_has_no_docs_endpoints() -> None:
    app = create_setup_app(database_url="postgresql+asyncpg://schema.invalid/schema")
    assert app.docs_url is None
    assert app.redoc_url is None


def test_setup_app_does_not_expose_normal_readiness() -> None:
    assert ("/ready", "GET") not in _route_method_pairs()
