"""Tests for admin media API endpoints."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import FastAPI
from httpx2 import Client, Response

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.media_asset_cleanup_repository import AdminMediaCleanupStatus
from filomesa.domain.value_objects.identifiers import ScanRunId
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.admin.media import router
from filomesa.presentation.api.auth import AuthTokenSource, CurrentAuthContext, get_current_auth_context
from filomesa.presentation.dependencies.admin_usecase_dependencies import get_admin_media_usecase
from filomesa.usecase.auth.get_current_user import AuthMethod
from filomesa.usecase.media.admin_media_models import (
    MAX_ADMIN_MEDIA_OPERATION_ITEMS,
    AdminMediaAssetListRequest,
    AdminMediaAssetListResponse,
    AdminMediaOperationKind,
    AdminMediaOperationResponse,
    AdminMediaOrphanListResponse,
    AdminMediaScanRunListResponse,
    AdminMediaScanRunResponse,
    AdminMediaScanRunStatus,
    AdminMediaScanRunSummary,
)
from tests.factories import make_http_test_client


def _operation_response() -> AdminMediaOperationResponse:
    return AdminMediaOperationResponse(
        operation_id=uuid.uuid4(),
        operation_kind=AdminMediaOperationKind.DELETE_ASSETS,
        dry_run=True,
        matched_count=0,
        deleted_count=0,
        skipped_count=0,
        failed_count=0,
        total_size_bytes=0,
        items=(),
    )


class _FakeAdminMediaUseCase:
    def __init__(self) -> None:
        self.list_assets_called = False
        self.list_assets_request: object | None = None
        self.delete_assets_called = False
        self.retry_deleting_called = False
        self.list_orphans_called = False
        self.delete_orphans_called = False
        self.create_scan_run_called = False
        self.list_scan_runs_called = False
        self.get_scan_run_called = False
        self.scan_run_to_return: AdminMediaScanRunResponse | None = None
        self.scan_run_not_found = False

    async def list_assets(self, request: object) -> AdminMediaAssetListResponse:
        self.list_assets_called = True
        self.list_assets_request = request
        return AdminMediaAssetListResponse(items=(), next_cursor=None)

    async def delete_assets(self, request: object) -> AdminMediaOperationResponse:
        _ = request
        self.delete_assets_called = True
        return _operation_response()

    async def retry_deleting(self, request: object) -> AdminMediaOperationResponse:
        _ = request
        self.retry_deleting_called = True
        return _operation_response()

    async def list_orphans(self, request: object) -> AdminMediaOrphanListResponse:
        _ = request
        self.list_orphans_called = True
        return AdminMediaOrphanListResponse(items=(), next_cursor=None, scanned_count=0, truncated=False)

    async def delete_orphans(self, request: object) -> AdminMediaOperationResponse:
        _ = request
        self.delete_orphans_called = True
        return _operation_response()

    async def create_scan_run(self, request: object) -> AdminMediaScanRunResponse:
        _ = request
        self.create_scan_run_called = True
        assert self.scan_run_to_return is not None
        return self.scan_run_to_return

    async def list_scan_runs(self, filters: object = None) -> AdminMediaScanRunListResponse:
        _ = filters
        self.list_scan_runs_called = True
        assert self.scan_run_to_return is not None
        return AdminMediaScanRunListResponse(items=(self.scan_run_to_return,), next_cursor=None)

    async def get_scan_run(self, scan_run_id: ScanRunId) -> AdminMediaScanRunResponse:
        _ = scan_run_id
        self.get_scan_run_called = True
        if self.scan_run_not_found:
            raise AppException(ServerErrorCode.NOT_FOUND, "Admin media scan run was not found")
        assert self.scan_run_to_return is not None
        return self.scan_run_to_return


def _scan_run_response(scan_run_id: uuid.UUID, actor_id: uuid.UUID) -> AdminMediaScanRunResponse:
    now = datetime.now(UTC)
    return AdminMediaScanRunResponse(
        scan_run_id=scan_run_id,
        actor_user_id=actor_id,
        status=AdminMediaScanRunStatus.COMPLETED,
        criteria={"limit": 1},
        summary=AdminMediaScanRunSummary(
            scanned_count=1,
            orphaned_storage_count=0,
            missing_storage_count=0,
            pending_count=0,
            pages_scanned=1,
            truncated=False,
        ),
        created_at=now,
        started_at=now,
        completed_at=now,
    )


def test_list_admin_media_assets_requires_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.USER, usecase=usecase)

    response = _get(client, "/api/admin/media/assets")

    assert response.status_code == 403
    assert not usecase.list_assets_called


def test_list_admin_media_assets_allows_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _get(client, "/api/admin/media/assets")

    assert response.status_code == 200
    assert response.json() == {"items": [], "next_cursor": None}
    assert usecase.list_assets_called


def test_list_admin_media_assets_forwards_cleanup_status_query_param() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _get(client, "/api/admin/media/assets?cleanup_status=eligible")

    assert response.status_code == 200
    request = usecase.list_assets_request
    assert isinstance(request, AdminMediaAssetListRequest)
    assert request.cleanup_status == AdminMediaCleanupStatus.ELIGIBLE


def test_delete_admin_media_assets_requires_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.USER, usecase=usecase)

    response = _post(
        client,
        "/api/admin/media/assets/deletions",
        json={"dry_run": True, "media_asset_ids": [str(uuid.uuid4())]},
    )

    assert response.status_code == 403
    assert not usecase.delete_assets_called


def test_delete_admin_media_assets_allows_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _post(
        client,
        "/api/admin/media/assets/deletions",
        json={"dry_run": True, "media_asset_ids": [str(uuid.uuid4())]},
    )

    assert response.status_code == 200
    assert usecase.delete_assets_called


def test_retry_admin_media_deleting_assets_requires_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.USER, usecase=usecase)

    response = _post(
        client,
        "/api/admin/media/assets/deletions/retry",
        json={"dry_run": True, "media_asset_ids": [str(uuid.uuid4())]},
    )

    assert response.status_code == 403
    assert not usecase.retry_deleting_called


def test_retry_admin_media_deleting_assets_allows_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _post(
        client,
        "/api/admin/media/assets/deletions/retry",
        json={"dry_run": True, "media_asset_ids": [str(uuid.uuid4())]},
    )

    assert response.status_code == 200
    assert usecase.retry_deleting_called


def test_list_admin_media_orphans_requires_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.USER, usecase=usecase)

    response = _get(client, "/api/admin/media/orphans")

    assert response.status_code == 403
    assert not usecase.list_orphans_called


def test_list_admin_media_orphans_allows_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _get(client, "/api/admin/media/orphans")

    assert response.status_code == 200
    assert response.json() == {"items": [], "next_cursor": None, "scanned_count": 0, "truncated": False}
    assert usecase.list_orphans_called


def test_delete_admin_media_orphans_requires_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.USER, usecase=usecase)

    response = _post(
        client,
        "/api/admin/media/orphans/deletions",
        json={"dry_run": True, "orphan_candidate_ids": ["candidate-a"]},
    )

    assert response.status_code == 403
    assert not usecase.delete_orphans_called


def test_delete_admin_media_orphans_allows_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _post(
        client,
        "/api/admin/media/orphans/deletions",
        json={"dry_run": True, "orphan_candidate_ids": ["candidate-a"]},
    )

    assert response.status_code == 200
    assert usecase.delete_orphans_called


def test_delete_admin_media_assets_validates_non_empty_selection() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _post(client, "/api/admin/media/assets/deletions", json={"dry_run": True, "media_asset_ids": []})

    assert response.status_code == 422
    assert not usecase.list_assets_called


def test_delete_admin_media_assets_rejects_selection_over_operation_limit() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _post(
        client,
        "/api/admin/media/assets/deletions",
        json={
            "dry_run": True,
            "media_asset_ids": [str(uuid.uuid4()) for _ in range(MAX_ADMIN_MEDIA_OPERATION_ITEMS + 1)],
        },
    )

    assert response.status_code == 422
    assert not usecase.list_assets_called


def test_delete_admin_media_orphans_rejects_selection_larger_than_batch_limit() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _post(
        client,
        "/api/admin/media/orphans/deletions",
        json={
            "dry_run": True,
            "batch_limit": 1,
            "orphan_candidate_ids": ["candidate-a", "candidate-b"],
        },
    )

    assert response.status_code == 422
    assert not usecase.list_assets_called


def test_create_admin_media_scan_run_requires_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.USER, usecase=usecase)

    response = _post(client, "/api/admin/media/scan/runs", json={"reason": "routine scan"})

    assert response.status_code == 403
    assert not usecase.create_scan_run_called


def test_create_admin_media_scan_run_returns_db_backed_response() -> None:
    usecase = _FakeAdminMediaUseCase()
    scan_run_id = uuid.uuid4()
    actor_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    usecase.scan_run_to_return = _scan_run_response(scan_run_id, actor_id)
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _post(client, "/api/admin/media/scan/runs", json={"reason": "routine scan"})

    assert response.status_code == 200
    body = response.json()
    assert body["scan_run_id"] == str(scan_run_id)
    assert body["status"] == "completed"
    assert usecase.create_scan_run_called


def test_list_admin_media_scan_runs_requires_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.USER, usecase=usecase)

    response = _get(client, "/api/admin/media/scan/runs")

    assert response.status_code == 403
    assert not usecase.list_scan_runs_called


def test_list_admin_media_scan_runs_returns_persisted_runs() -> None:
    usecase = _FakeAdminMediaUseCase()
    scan_run_id = uuid.uuid4()
    actor_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    usecase.scan_run_to_return = _scan_run_response(scan_run_id, actor_id)
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _get(client, "/api/admin/media/scan/runs")

    assert response.status_code == 200
    body = response.json()
    assert [item["scan_run_id"] for item in body["items"]] == [str(scan_run_id)]
    assert usecase.list_scan_runs_called


def test_get_admin_media_scan_run_requires_admin_role() -> None:
    usecase = _FakeAdminMediaUseCase()
    client = _client_for(user_role=UserRole.USER, usecase=usecase)

    response = _get(client, f"/api/admin/media/scan/runs/{uuid.uuid4()}")

    assert response.status_code == 403
    assert not usecase.get_scan_run_called


def test_get_admin_media_scan_run_returns_db_backed_response() -> None:
    usecase = _FakeAdminMediaUseCase()
    scan_run_id = uuid.uuid4()
    actor_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    usecase.scan_run_to_return = _scan_run_response(scan_run_id, actor_id)
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _get(client, f"/api/admin/media/scan/runs/{scan_run_id}")

    assert response.status_code == 200
    assert response.json()["scan_run_id"] == str(scan_run_id)
    assert usecase.get_scan_run_called


def test_get_admin_media_scan_run_returns_404_for_missing_run() -> None:
    usecase = _FakeAdminMediaUseCase()
    usecase.scan_run_not_found = True
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _get(client, f"/api/admin/media/scan/runs/{uuid.uuid4()}")

    assert response.status_code == 404


def test_admin_media_scan_run_response_does_not_expose_complete_storage_key() -> None:
    usecase = _FakeAdminMediaUseCase()
    scan_run_id = uuid.uuid4()
    actor_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    usecase.scan_run_to_return = _scan_run_response(scan_run_id, actor_id)
    client = _client_for(user_role=UserRole.ADMIN, usecase=usecase)

    response = _get(client, f"/api/admin/media/scan/runs/{scan_run_id}")

    body = response.json()
    assert "storage_key" not in body
    assert "storage_key_digest" not in body["summary"]
    assert "owner_breakdown" not in body["summary"]
    assert "item_sample" not in body["summary"]


def _client_for(*, user_role: UserRole, usecase: _FakeAdminMediaUseCase) -> Client:
    app = FastAPI()
    add_exception_handlers(app)
    app.include_router(router)

    async def override_current_user() -> User:
        user = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            username="admin-media-test",
            email=None,
            role=user_role,
            is_active=True,
        )
        return user

    async def override_current_auth() -> CurrentAuthContext:
        user = await override_current_user()
        return CurrentAuthContext(
            user=user,
            auth_method=AuthMethod.SESSION,
            token_source=AuthTokenSource.HEADER,
            effective_role=user.role,
        )

    app.dependency_overrides[get_current_auth_context] = override_current_auth
    app.dependency_overrides[get_admin_media_usecase] = lambda: usecase
    return make_http_test_client(app)


def _get(client: Client, path: str) -> Response:
    return client.get(path)


def _post(client: Client, path: str, *, json: dict[str, object]) -> Response:
    return client.post(path, json=json)
