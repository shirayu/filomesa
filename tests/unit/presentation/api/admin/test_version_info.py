"""Tests for administrator build and compatibility version information."""

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.llama_swap_version import LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.migrations import DatabaseMigrationState, MigrationHeadStatus
from filomesa.infrastructure.database.runtime_diagnostics import RuntimeDatabaseInfo
from filomesa.infrastructure.project_info import ProjectInfo
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.admin import version_info
from filomesa.presentation.api.auth import AuthTokenSource, CurrentAuthContext, get_current_auth_context
from filomesa.presentation.constants import APIPrefix, APIRoute
from filomesa.presentation.dependencies.admin_usecase_dependencies import get_check_release_update_usecase
from filomesa.presentation.dependencies.infrastructure_dependencies import get_database_manager
from filomesa.presentation.schemas.export import ExportFormatVersion as PresentationExportFormatVersion
from filomesa.usecase.auth.get_current_user import AuthMethod
from filomesa.usecase.export.portable_document import ExportFormatVersion
from filomesa.usecase.release_update import CheckReleaseUpdateUseCase


class _UnavailableReleaseSource:
    async def get_latest_stable_release(self):
        return None


def _user(role: UserRole) -> User:
    return User(
        id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        username="testuser",
        email="test@example.com",
        role=role,
        is_active=True,
        created_at=datetime.now(UTC),
    )


def _client(role: UserRole | None = None) -> TestClient:
    app = FastAPI()
    app.include_router(version_info.router)
    if role is not None:
        user = _user(role)
        app.dependency_overrides[get_current_auth_context] = lambda: CurrentAuthContext(
            user=user,
            auth_method=AuthMethod.SESSION,
            token_source=AuthTokenSource.HEADER,
            effective_role=user.role,
        )
    else:

        def unauthenticated() -> CurrentAuthContext:
            raise HTTPException(status_code=401)

        app.dependency_overrides[get_current_auth_context] = unauthenticated
    app.dependency_overrides[get_check_release_update_usecase] = lambda: CheckReleaseUpdateUseCase(
        _UnavailableReleaseSource()
    )
    app.dependency_overrides[get_database_manager] = lambda: MagicMock()
    add_exception_handlers(app)
    return TestClient(app)


_READ = "filomesa.presentation.api.admin.version_info.read_runtime_database_info"
_PATH = f"{APIPrefix.API}/admin{APIRoute.ADMIN_VERSION_INFO}"


def _info(status: MigrationHeadStatus, current: tuple[str, ...]) -> RuntimeDatabaseInfo:
    return RuntimeDatabaseInfo(
        engine_version="16.4",
        migration=DatabaseMigrationState(status=status, expected_head="head_c", current_revisions=current),
    )


@pytest.fixture(autouse=True)
def _database_available():
    with patch(_READ, new=AsyncMock(return_value=_info(MigrationHeadStatus.CURRENT, ("head_c",)))):
        yield


@pytest.mark.parametrize(
    ("status", "current", "expected_status", "expected_current"),
    [
        (MigrationHeadStatus.CURRENT, ("head_c",), "current", ["head_c"]),
        (MigrationHeadStatus.KNOWN_OLDER, ("head_b",), "known_older", ["head_b"]),
        (MigrationHeadStatus.UNVERSIONED, (), "unversioned", []),
        (MigrationHeadStatus.UNKNOWN, ("zzz",), "unknown", ["zzz"]),
        (MigrationHeadStatus.MULTIPLE, ("head_a", "head_b"), "multiple", ["head_a", "head_b"]),
    ],
)
def test_version_info_database_section_for_each_migration_status(
    status: MigrationHeadStatus, current: tuple[str, ...], expected_status: str, expected_current: list[str]
) -> None:
    with patch(_READ, new=AsyncMock(return_value=_info(status, current))):
        with _client(UserRole.ADMIN) as client:
            payload = client.get(_PATH).json()

    assert payload["database"] == {
        "availability": "available",
        "engine_version": "16.4",
        "migration": {
            "status": expected_status,
            "expected_head": "head_c",
            "current_revisions": expected_current,
        },
    }


def test_version_info_database_unavailable_keeps_build_fields_and_hides_details() -> None:
    expected_info = ProjectInfo(
        title="filomesa", description="FiloMesa", version="2026.10.23.1", source_revision="a" * 40
    )
    with (
        patch(_READ, new=AsyncMock(return_value=None)),
        patch.object(ProjectInfo, "load_from_pyproject", return_value=expected_info),
        _client(UserRole.ADMIN) as client,
    ):
        response = client.get(_PATH)

    assert response.status_code == 200
    payload = response.json()
    assert payload["database"] == {"availability": "unavailable", "engine_version": None, "migration": None}
    assert payload["build"] == {"application_version": "2026.10.23.1", "source_revision": "a" * 40}
    assert payload["internal"]["runtime_contract_version"] == 1
    assert set(payload["database"]) == {"availability", "engine_version", "migration"}


def test_version_info_is_admin_only() -> None:
    path = f"{APIPrefix.API}/admin{APIRoute.ADMIN_VERSION_INFO}"

    with _client() as client:
        assert client.get(path).status_code == 401

    with _client(UserRole.USER) as client:
        assert client.get(path).status_code == 403

    with _client(UserRole.ADMIN) as client:
        assert client.get(path).status_code == 200


def test_version_info_projects_owner_versions_and_closed_portable_set() -> None:
    fixture_path = Path("tests/fixtures/version_info/portable_compatibility.json")
    expected_portable = json.loads(fixture_path.read_text())
    expected_info = ProjectInfo(
        title="filomesa", description="FiloMesa", version="2026.10.23.1", source_revision="a" * 40
    )
    with patch.object(ProjectInfo, "load_from_pyproject", return_value=expected_info):
        with _client(UserRole.ADMIN) as client:
            response = client.get(f"{APIPrefix.API}/admin{APIRoute.ADMIN_VERSION_INFO}")

    assert response.status_code == 200
    payload = response.json()
    assert payload["build"] == {"application_version": "2026.10.23.1", "source_revision": "a" * 40}
    assert payload["internal"] == {
        "runtime_contract_version": 1,
        "workflow_schema_version": 4,
    }
    assert payload["portable"] == expected_portable
    assert payload["external"] == {"llama_swap_minimum_supported_version": "v278"}
    assert payload["external"]["llama_swap_minimum_supported_version"] == LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION
    assert payload["release_update"] == {
        "status": "unavailable",
        "current_version": "2026.10.23.1",
        "latest_stable_version": None,
        "release_url": None,
    }
    assert PresentationExportFormatVersion is ExportFormatVersion
