"""Contract tests for the public durable runtime version fence."""

import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute
from pydantic import BaseModel
from starlette.types import Message, Receive, Scope, Send

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import (
    RUNTIME_CONTRACT_VERSION_HEADER,
    RuntimeEndpointId,
)
from filomesa.presentation.api.admin.users import router as admin_users_router
from filomesa.presentation.api.chat_import import router as chat_import_router
from filomesa.presentation.api.chat_message_delete import router as chat_message_delete_router
from filomesa.presentation.api.chat_message_stop import router as chat_message_stop_router
from filomesa.presentation.api.chat_messages import router as chat_messages_router
from filomesa.presentation.api.chat_session_mutations import router as chat_session_mutations_router
from filomesa.presentation.api.chat_sessions_detail import router as chat_sessions_detail_router
from filomesa.presentation.api.chat_sessions_list import router as chat_sessions_list_router
from filomesa.presentation.api.export_jobs import router as export_jobs_router
from filomesa.presentation.api.runtime_history import router as runtime_history_router
from filomesa.presentation.api.workflow_execution import router as workflow_execution_router
from filomesa.presentation.dependencies.infrastructure_dependencies import get_public_runtime_write_unit_of_work
from filomesa.presentation.runtime_contract import (
    RUNTIME_ENDPOINT_INVENTORY,
    RuntimeCapability,
    RuntimeContractVersionMiddleware,
    is_version_fenced_request,
)
from filomesa.presentation.runtime_route_registration import (
    RuntimeAPIRouter,
    RuntimeWriteDependencyContract,
    collect_runtime_route_contracts,
)
from tests.factories import make_http_test_client

ENDPOINT_INVENTORY_FIXTURE = Path("tests/fixtures/chat_runtime/endpoint-inventory.json")


class RequiredBody(BaseModel):
    value: str


def _build_app(effect_count: dict[str, int]) -> FastAPI:
    app = FastAPI()
    app.add_middleware(RuntimeContractVersionMiddleware)

    async def dependency() -> None:
        effect_count["dependency"] += 1

    @app.post("/api/sessions/{session_id}/messages")
    async def protected_route(
        session_id: uuid.UUID,
        body: RequiredBody,
        _: None = Depends(dependency),
    ) -> dict[str, str]:
        effect_count["handler"] += 1
        return {"session_id": str(session_id), "value": body.value}

    _ = protected_route

    return app


def _build_catch_all_app(effect_count: dict[str, int]) -> FastAPI:
    app = FastAPI()
    app.add_middleware(RuntimeContractVersionMiddleware)

    async def dependency() -> None:
        effect_count["dependency"] += 1

    @app.api_route(
        "/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        dependencies=[Depends(dependency)],
    )
    async def downstream(path: str) -> dict[str, str]:
        effect_count["handler"] += 1
        return {"path": path}

    _ = downstream

    return app


def test_mismatch_precedes_body_and_dependencies() -> None:
    effects = {"dependency": 0, "handler": 0}
    client = make_http_test_client(_build_app(effects))

    response = client.post("/api/sessions/not-a-uuid/messages", content=b"not-json")

    assert response.status_code == 409
    assert response.json()["error_code"] == "error.server.runtimeContractVersionMismatch"
    assert response.json()["expected_version"] == 1
    assert response.json()["upgrade_required"] is True
    assert effects == {"dependency": 0, "handler": 0}


@pytest.mark.parametrize(
    ("method", "path", "expected"),
    [
        ("POST", "/api/sessions/session/messages", True),
        ("POST", "/api/sessions/session/messages/extra", False),
        ("GET", "/api/sessions/session/runtime/history", True),
        ("POST", "/api/sessions/session/runtime/history", False),
        ("POST", "/api/sessions", True),
        ("POST", "/api/sessions/", False),
    ],
)
def test_version_fence_matches_inventory_paths_structurally(method: str, path: str, expected: bool) -> None:
    assert is_version_fenced_request(method, path) is expected


@pytest.mark.asyncio
async def test_mismatch_response_reuses_short_circuit_occurrence() -> None:
    app = FastAPI()
    app.state.settings = SimpleNamespace(environment="production", error_debug_details_enabled=False)

    async def downstream(_scope: Scope, _receive: Receive, _send: Send) -> None:
        raise AssertionError("version mismatch must short-circuit downstream")

    middleware = RuntimeContractVersionMiddleware(downstream)
    scope: Scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/sessions/session/messages",
        "headers": [],
        "state": {},
        "app": app,
    }
    messages: list[Message] = []

    async def receive() -> Message:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: Message) -> None:
        messages.append(message)

    await middleware(scope, receive, send)

    body = b"".join(
        message["body"]
        for message in messages
        if message["type"] == "http.response.body" and isinstance(message["body"], bytes)
    )
    payload = json.loads(body)
    assert payload["error_id"] == str(scope["state"]["error_occurrence_context"].error_id)


def test_every_inventory_row_rejects_old_or_malformed_request_without_downstream_effects() -> None:
    fixture = json.loads(ENDPOINT_INVENTORY_FIXTURE.read_text(encoding="utf-8"))
    observed: list[tuple[str, str, str]] = []

    for row in fixture["endpoints"]:
        effects = {"dependency": 0, "handler": 0}
        client = make_http_test_client(_build_catch_all_app(effects))
        path = (
            row["path"]
            .replace("{session_id}", "not-a-session")
            .replace("{message_id}", "not-a-message")
            .replace("{message_id:uuid}", "00000000-0000-0000-0000-000000000001")
            .replace("{job_id}", "not-a-job")
        )

        response = client.request(row["method"], path, content=b"old-or-malformed-body")

        assert response.status_code == 409
        payload = response.json()
        assert payload["error_code"] == "error.server.runtimeContractVersionMismatch"
        assert payload["expected_version"] == 1
        assert payload["upgrade_required"] is True
        assert effects == {"dependency": 0, "handler": 0}
        observed.append((row["inventory_id"], row["method"], row["path"]))

    assert len(observed) == 23
    assert len(set(observed)) == 23


def test_matching_version_continues_request_pipeline() -> None:
    effects = {"dependency": 0, "handler": 0}
    client = make_http_test_client(_build_app(effects))
    session_id = uuid.uuid4()

    response = client.post(
        f"/api/sessions/{session_id}/messages",
        headers={RUNTIME_CONTRACT_VERSION_HEADER: "1"},
        json={"value": "accepted"},
    )

    assert response.status_code == 200
    assert effects == {"dependency": 1, "handler": 1}


def test_inventory_matches_independent_fixture() -> None:
    fixture = json.loads(ENDPOINT_INVENTORY_FIXTURE.read_text(encoding="utf-8"))
    expected = {
        (
            row["inventory_id"]
            .removesuffix("-send")
            .removesuffix("-edit-submit")
            .removesuffix("-resend")
            .removesuffix("-regenerate"),
            row["method"],
            row["path"],
            row["discriminator"],
            row["provider_effect"],
            row["db_effect"],
        )
        for row in fixture["endpoints"]
    }
    actual = {
        (
            row.endpoint_id.value,
            row.method.value,
            row.path_template,
            row.operation.value,
            row.provider_effect,
            row.capability == RuntimeCapability.WRITE,
        )
        for row in RUNTIME_ENDPOINT_INVENTORY
    }
    assert actual == expected
    assert len(RUNTIME_ENDPOINT_INVENTORY) == 23


def test_registered_runtime_routes_match_inventory_bidirectionally() -> None:
    routers = (
        chat_messages_router,
        chat_session_mutations_router,
        chat_import_router,
        chat_sessions_list_router,
        chat_sessions_detail_router,
        chat_message_delete_router,
        chat_message_stop_router,
        runtime_history_router,
        workflow_execution_router,
        admin_users_router,
        export_jobs_router,
    )
    registered = collect_runtime_route_contracts(
        route for router in routers for route in router.routes if isinstance(route, APIRoute)
    )

    assert {row.model_dump_json() for row in registered} == {
        row.model_dump_json() for row in RUNTIME_ENDPOINT_INVENTORY
    }
    assert len(registered) == len(RUNTIME_ENDPOINT_INVENTORY) == 23


def test_dependency_edge_extractor_ignores_non_callable_parent_and_collects_callable_children() -> None:
    from filomesa.presentation.runtime_route_validation import _dependency_edges

    class NonCallableParent:
        call = object()
        dependencies = ()

    route_without_callable_parent = type("Route", (), {"dependant": NonCallableParent()})()
    assert _dependency_edges(route_without_callable_parent) == ()  # pyright: ignore[reportArgumentType] - non-APIRoute regression

    async def child_dependency() -> None:
        return None

    async def endpoint(_: None = Depends(child_dependency)) -> None:
        return None

    route = APIRoute("/with-dependency", endpoint, methods=["GET"])

    assert _dependency_edges(route) == ((endpoint, "_", child_dependency),)

    route_with_non_callable_child = SimpleNamespace(
        dependant=SimpleNamespace(call=endpoint, dependencies=(SimpleNamespace(call=object(), dependencies=()),))
    )
    assert _dependency_edges(route_with_non_callable_child) == ()  # pyright: ignore[reportArgumentType] - non-APIRoute regression


def test_runtime_route_validation_rejects_unknown_dependency_consumer(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.presentation.runtime_route_validation as validation

    router = RuntimeAPIRouter(prefix="/api")

    @router.runtime_endpoint(RuntimeEndpointId.SESSION_CREATE)
    async def create_session() -> None:  # pyright: ignore[reportUnusedFunction]  # FastAPI registers this route
        return None

    route = next(route for route in router.routes if isinstance(route, APIRoute))
    monkeypatch.setattr(
        validation,
        "RUNTIME_WRITE_DEPENDENCY_CONTRACTS",
        {
            RuntimeEndpointId.SESSION_CREATE: RuntimeWriteDependencyContract(
                handler_parameter="usecase",
                consumer_module="filomesa.presentation.dependencies.chat_usecase_dependencies",
                consumer_name="missing_dependency_consumer",
                consumer_parameter="uow",
            )
        },
    )

    with pytest.raises(AppException, match="unknown dependency consumer"):
        validation._validate_runtime_route(route, (), get_public_runtime_write_unit_of_work)


def test_runtime_route_validation_rejects_public_provider_on_unregistered_route() -> None:
    from filomesa.presentation.runtime_route_validation import _validate_runtime_route

    async def endpoint() -> None:
        return None

    route = APIRoute("/safe", endpoint, methods=["GET"])

    with pytest.raises(AppException, match="non-runtime route"):
        _validate_runtime_route(
            route,
            ((endpoint, "uow", get_public_runtime_write_unit_of_work),),
            get_public_runtime_write_unit_of_work,
        )


def test_runtime_route_validation_rejects_runtime_read_write_authority(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.presentation.runtime_route_validation as validation

    router = RuntimeAPIRouter(prefix="/api")

    @router.runtime_endpoint(RuntimeEndpointId.RUNTIME_HISTORY)
    async def runtime_history() -> None:
        return None

    route = next(route for route in router.routes if isinstance(route, APIRoute))

    with pytest.raises(AppException, match="runtime-read route"):
        validation._validate_runtime_route(
            route,
            ((runtime_history, "uow", get_public_runtime_write_unit_of_work),),
            get_public_runtime_write_unit_of_work,
        )

    monkeypatch.setattr(
        validation,
        "RUNTIME_WRITE_DEPENDENCY_CONTRACTS",
        {
            RuntimeEndpointId.RUNTIME_HISTORY: RuntimeWriteDependencyContract(
                handler_parameter="usecase",
                consumer_module="filomesa.presentation.dependencies.chat_usecase_dependencies",
                consumer_name="get_runtime_history_usecase",
                consumer_parameter="uow",
            )
        },
    )
    with pytest.raises(AppException, match="runtime-read route"):
        validation._validate_runtime_route(route, (), get_public_runtime_write_unit_of_work)


def test_runtime_route_validation_rejects_write_route_without_dependency_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import filomesa.presentation.runtime_route_validation as validation

    router = RuntimeAPIRouter(prefix="/api")

    @router.runtime_endpoint(RuntimeEndpointId.SESSION_CREATE)
    async def create_session() -> None:  # pyright: ignore[reportUnusedFunction]  # FastAPI registers this route
        return None

    route = next(route for route in router.routes if isinstance(route, APIRoute))
    monkeypatch.setattr(validation, "RUNTIME_WRITE_DEPENDENCY_CONTRACTS", {})

    with pytest.raises(AppException, match="has no dependency contract"):
        validation._validate_runtime_route(route, (), get_public_runtime_write_unit_of_work)


def test_validate_runtime_dependency_paths_filters_non_api_routes(monkeypatch: pytest.MonkeyPatch) -> None:
    from starlette.routing import Route

    import filomesa.presentation.runtime_route_validation as validation

    calls: list[object] = []

    def fake_validate_runtime_route(*args: object, **kwargs: object) -> None:
        calls.append(args)

    monkeypatch.setattr(validation, "_validate_runtime_route", fake_validate_runtime_route)

    async def endpoint() -> None:
        return None

    validation.validate_runtime_dependency_paths((Route("/health", endpoint),))

    assert calls == []


@pytest.mark.parametrize("header_value", ["chat-runtime-v1", "2", "01", "1.0", ""])
def test_non_current_version_header_is_rejected(header_value: str) -> None:
    effects = {"dependency": 0, "handler": 0}
    client = make_http_test_client(_build_app(effects))

    response = client.post(
        f"/api/sessions/{uuid.uuid4()}/messages",
        headers={RUNTIME_CONTRACT_VERSION_HEADER: header_value},
        json={"value": "rejected"},
    )

    assert response.status_code == 409
    assert response.json()["expected_version"] == 1
    assert isinstance(response.json()["expected_version"], int)
    assert effects == {"dependency": 0, "handler": 0}
