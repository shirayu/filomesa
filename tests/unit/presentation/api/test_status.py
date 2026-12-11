"""Tests for status endpoint."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from filomesa.domain.entities.user import User
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api import status as status_api
from filomesa.presentation.api.auth import AuthTokenSource, CurrentAuthContext, get_current_auth_context
from filomesa.presentation.constants import APIPrefix, APIRoute
from filomesa.presentation.dependencies.infrastructure_dependencies import get_database_manager
from filomesa.presentation.dependencies.media_dependencies import get_storage_service
from filomesa.usecase.auth.get_current_user import AuthMethod

_PROBE = "filomesa.presentation.api.status.probe_runtime_database_connection"


def _storage(healthy: bool) -> AsyncMock:
    storage_service = AsyncMock(spec=MediaStorageInterface)
    storage_service.check_health.return_value = healthy
    return storage_service


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("database_ok", "storage_ok", "overall"),
    [(True, True, "healthy"), (False, True, "unhealthy"), (True, False, "unhealthy"), (False, False, "unhealthy")],
)
async def test_build_status_response_maps_component_probes(database_ok: bool, storage_ok: bool, overall: str) -> None:
    database_manager = MagicMock()
    with patch(_PROBE, new=AsyncMock(return_value=database_ok)) as probe:
        result = await status_api._build_status_response(database_manager, _storage(storage_ok))

    probe.assert_awaited_once_with(database_manager)
    assert result.status == overall
    assert result.database.connected is database_ok
    assert result.database.health == ("ok" if database_ok else "error")
    assert result.storage.connected is storage_ok
    assert result.storage.health == ("ok" if storage_ok else "error")


def test_storage_schema_states_head_reachability_not_write_capability() -> None:
    description = status_api.StorageStatus.model_fields["connected"].description or ""
    assert "HEAD" in description
    assert "does not imply" in description


def _client(role: UserRole | None) -> TestClient:
    app = FastAPI()
    app.include_router(status_api.router)
    if role is None:

        def unauthenticated() -> CurrentAuthContext:
            raise HTTPException(status_code=401)

        app.dependency_overrides[get_current_auth_context] = unauthenticated
    else:
        user = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            username="testuser",
            email="test@example.com",
            role=role,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        app.dependency_overrides[get_current_auth_context] = lambda: CurrentAuthContext(
            user=user,
            auth_method=AuthMethod.SESSION,
            token_source=AuthTokenSource.HEADER,
            effective_role=user.role,
        )
    app.dependency_overrides[get_database_manager] = lambda: MagicMock()
    app.dependency_overrides[get_storage_service] = lambda: _storage(True)
    add_exception_handlers(app)
    return TestClient(app)


def test_status_is_admin_only() -> None:
    path = f"{APIPrefix.API}{APIRoute.STATUS}"

    with patch(_PROBE, new=AsyncMock(return_value=True)):
        with _client(None) as client:
            assert client.get(path).status_code == 401
        with _client(UserRole.USER) as client:
            assert client.get(path).status_code == 403
        with _client(UserRole.ADMIN) as client:
            response = client.get(path)

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
