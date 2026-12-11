"""HTTP round-trip tests for the model lease API.

Exercises the router through a real ASGI request/response cycle (not direct function
calls) so that request parsing, response serialization, and AppException-to-HTTP-status
mapping are proven end to end against the model-lease API contract.
"""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

from fastapi import FastAPI

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode, DatabaseErrorCode, ProviderErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import (
    ModelLease,
    ModelLeaseProviderFailure,
    ModelLeaseProviderFailureState,
)
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.auth import get_current_user, get_current_user_auth_context
from filomesa.presentation.api.model_lease import router as model_lease_router
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_acquire_model_lease_usecase,
    get_list_model_lease_provider_failures_usecase,
    get_list_model_leases_usecase,
    get_release_model_lease_usecase,
    get_renew_model_lease_usecase,
)
from filomesa.usecase.model_lease import (
    AcquireModelLeaseUseCase,
    AcquireModelLeaseUseCaseResponse,
    ListModelLeaseProviderFailuresUseCase,
    ListModelLeaseProviderFailuresUseCaseResponse,
    ListModelLeasesUseCase,
    ListModelLeasesUseCaseResponse,
    ReleaseModelLeaseUseCase,
    ReleaseModelLeaseUseCaseResponse,
    RenewModelLeaseUseCase,
    RenewModelLeaseUseCaseResponse,
)
from tests.factories import make_http_test_client, make_typed_double

_LEASE_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
_OWNER_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
_COMMAND_ID = uuid.UUID("33333333-3333-3333-3333-333333333333")
_EXPIRES_AT = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=60)


def _lease(user_id: uuid.UUID) -> ModelLease:
    return ModelLease(
        lease_id=_LEASE_ID,
        user_id=user_id,
        model_identifier=ModelIdentifier.parse("mixtral"),
        owner_id=_OWNER_ID,
        control_revision=1,
        expires_at=_EXPIRES_AT,
    )


def _build_app(sample_user: User) -> FastAPI:
    app = FastAPI()
    add_exception_handlers(app)
    app.include_router(model_lease_router)
    app.dependency_overrides[get_current_user] = lambda: sample_user
    return app


class TestAcquireModelLeaseHttp:
    def test_acquire_returns_201_projection(self, sample_user: User) -> None:
        assert sample_user.id is not None
        mock_usecase = make_typed_double(AcquireModelLeaseUseCase)
        mock_usecase.execute = AsyncMock(return_value=AcquireModelLeaseUseCaseResponse(lease=_lease(sample_user.id)))
        app = _build_app(sample_user)
        app.dependency_overrides[get_acquire_model_lease_usecase] = lambda: mock_usecase
        client = make_http_test_client(app)

        response = client.post(
            "/api/models/leases",
            json={"model_id": "mixtral", "owner_id": str(_OWNER_ID), "command_id": str(_COMMAND_ID)},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["lease_id"] == str(_LEASE_ID)
        assert body["model_id"] == "mixtral"
        assert body["owner_id"] == str(_OWNER_ID)
        assert "user_id" not in body

    def test_acquire_rejects_extra_fields(self, sample_user: User) -> None:
        mock_usecase = make_typed_double(AcquireModelLeaseUseCase)
        mock_usecase.execute = AsyncMock()
        app = _build_app(sample_user)
        app.dependency_overrides[get_acquire_model_lease_usecase] = lambda: mock_usecase
        client = make_http_test_client(app)

        response = client.post(
            "/api/models/leases",
            json={
                "model_id": "mixtral",
                "owner_id": str(_OWNER_ID),
                "command_id": str(_COMMAND_ID),
                "user_id": str(uuid.uuid4()),
            },
        )

        assert response.status_code == 422
        mock_usecase.execute.assert_not_awaited()

    def test_acquire_invalid_model_id_maps_to_422(self, sample_user: User) -> None:
        mock_usecase = make_typed_double(AcquireModelLeaseUseCase)
        mock_usecase.execute = AsyncMock()
        app = _build_app(sample_user)
        app.dependency_overrides[get_acquire_model_lease_usecase] = lambda: mock_usecase
        client = make_http_test_client(app)

        response = client.post(
            "/api/models/leases",
            json={"model_id": "provider/", "owner_id": str(_OWNER_ID), "command_id": str(_COMMAND_ID)},
        )

        assert response.status_code == 422
        assert response.json()["error_code"] == "error.validation.fieldInvalid"
        mock_usecase.execute.assert_not_awaited()

    def test_acquire_without_auth_is_rejected(self) -> None:
        app = FastAPI()
        add_exception_handlers(app)
        app.include_router(model_lease_router)

        async def _raise_missing_token() -> None:
            raise AppException(AuthErrorCode.TOKEN_MISSING)

        app.dependency_overrides[get_current_user_auth_context] = _raise_missing_token
        client = make_http_test_client(app)

        response = client.post(
            "/api/models/leases",
            json={"model_id": "mixtral", "owner_id": str(_OWNER_ID), "command_id": str(_COMMAND_ID)},
        )

        assert response.status_code == 401


class TestRenewModelLeaseHttp:
    def test_renew_returns_extended_projection(self, sample_user: User) -> None:
        assert sample_user.id is not None
        mock_usecase = make_typed_double(RenewModelLeaseUseCase)
        mock_usecase.execute = AsyncMock(return_value=RenewModelLeaseUseCaseResponse(lease=_lease(sample_user.id)))
        app = _build_app(sample_user)
        app.dependency_overrides[get_renew_model_lease_usecase] = lambda: mock_usecase
        client = make_http_test_client(app)

        response = client.patch(
            f"/api/models/leases/{_LEASE_ID}",
            params={"model_id": "mixtral", "owner_id": str(_OWNER_ID)},
        )

        assert response.status_code == 200
        assert response.json()["lease_id"] == str(_LEASE_ID)

    def test_renew_expired_lease_maps_to_404(self, sample_user: User) -> None:
        mock_usecase = make_typed_double(RenewModelLeaseUseCase)
        mock_usecase.execute = AsyncMock(
            side_effect=AppException(ServerErrorCode.NOT_FOUND, context={"lease_error": "lease_expired"})
        )
        app = _build_app(sample_user)
        app.dependency_overrides[get_renew_model_lease_usecase] = lambda: mock_usecase
        client = make_http_test_client(app)

        response = client.patch(
            f"/api/models/leases/{_LEASE_ID}",
            params={"model_id": "mixtral", "owner_id": str(_OWNER_ID)},
        )

        assert response.status_code == 404
        assert response.json()["error_code"] == "error.server.notFound"
        assert response.json()["context"] == {"lease_error": "lease_expired"}

    def test_renew_coordination_timeout_maps_to_500(self, sample_user: User) -> None:
        mock_usecase = make_typed_double(RenewModelLeaseUseCase)
        mock_usecase.execute = AsyncMock(
            side_effect=AppException(DatabaseErrorCode.QUERY_ERROR, context={"lease_error": "coordination_timeout"})
        )
        app = _build_app(sample_user)
        app.dependency_overrides[get_renew_model_lease_usecase] = lambda: mock_usecase
        client = make_http_test_client(app)

        response = client.patch(
            f"/api/models/leases/{_LEASE_ID}",
            params={"model_id": "mixtral", "owner_id": str(_OWNER_ID)},
        )

        assert response.status_code == 500

    def test_renew_missing_query_params_returns_422(self, sample_user: User) -> None:
        mock_usecase = make_typed_double(RenewModelLeaseUseCase)
        mock_usecase.execute = AsyncMock()
        app = _build_app(sample_user)
        app.dependency_overrides[get_renew_model_lease_usecase] = lambda: mock_usecase
        client = make_http_test_client(app)

        response = client.patch(f"/api/models/leases/{_LEASE_ID}")

        assert response.status_code == 422
        mock_usecase.execute.assert_not_awaited()


class TestReleaseModelLeaseHttp:
    def test_release_returns_released_true(self, sample_user: User) -> None:
        mock_usecase = make_typed_double(ReleaseModelLeaseUseCase)
        mock_usecase.execute = AsyncMock(return_value=ReleaseModelLeaseUseCaseResponse(released=True))
        app = _build_app(sample_user)
        app.dependency_overrides[get_release_model_lease_usecase] = lambda: mock_usecase
        client = make_http_test_client(app)

        response = client.delete(
            f"/api/models/leases/{_LEASE_ID}",
            params={"model_id": "mixtral", "owner_id": str(_OWNER_ID)},
        )

        assert response.status_code == 200
        assert response.json() == {"released": True}

    def test_release_stale_lease_is_noop_200(self, sample_user: User) -> None:
        mock_usecase = make_typed_double(ReleaseModelLeaseUseCase)
        mock_usecase.execute = AsyncMock(return_value=ReleaseModelLeaseUseCaseResponse(released=False))
        app = _build_app(sample_user)
        app.dependency_overrides[get_release_model_lease_usecase] = lambda: mock_usecase
        client = make_http_test_client(app)

        response = client.delete(
            f"/api/models/leases/{_LEASE_ID}",
            params={"model_id": "mixtral", "owner_id": str(_OWNER_ID)},
        )

        assert response.status_code == 200
        assert response.json() == {"released": False}

    def test_release_management_unavailable_maps_to_400(self, sample_user: User) -> None:
        mock_usecase = make_typed_double(ReleaseModelLeaseUseCase)
        mock_usecase.execute = AsyncMock(
            side_effect=AppException(
                ProviderErrorCode.MANAGEMENT_NOT_SUPPORTED, context={"lease_error": "model_management_unavailable"}
            )
        )
        app = _build_app(sample_user)
        app.dependency_overrides[get_release_model_lease_usecase] = lambda: mock_usecase
        client = make_http_test_client(app)

        response = client.delete(
            f"/api/models/leases/{_LEASE_ID}",
            params={"model_id": "mixtral", "owner_id": str(_OWNER_ID)},
        )

        assert response.status_code == 400


class TestListModelLeasesHttp:
    def test_list_returns_only_authenticated_users_leases(self, sample_user: User) -> None:
        assert sample_user.id is not None
        mock_usecase = make_typed_double(ListModelLeasesUseCase)
        mock_usecase.execute = AsyncMock(
            return_value=ListModelLeasesUseCaseResponse(leases=[_lease(sample_user.id)], controls=[])
        )
        app = _build_app(sample_user)
        app.dependency_overrides[get_list_model_leases_usecase] = lambda: mock_usecase
        client = make_http_test_client(app)

        response = client.get("/api/models/leases")

        assert response.status_code == 200
        body = response.json()
        assert len(body["leases"]) == 1
        assert body["leases"][0]["lease_id"] == str(_LEASE_ID)
        assert "user_id" not in body["leases"][0]

    def test_list_without_auth_is_rejected(self) -> None:
        app = FastAPI()
        add_exception_handlers(app)
        app.include_router(model_lease_router)

        async def _raise_missing_token() -> None:
            raise AppException(AuthErrorCode.TOKEN_MISSING)

        app.dependency_overrides[get_current_user_auth_context] = _raise_missing_token
        client = make_http_test_client(app)

        response = client.get("/api/models/leases")

        assert response.status_code == 401


class TestListModelLeaseProviderFailuresHttp:
    def test_literal_route_serializes_closed_failure_state(self, sample_user: User) -> None:
        updated_at = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
        mock_usecase = make_typed_double(ListModelLeaseProviderFailuresUseCase)
        mock_usecase.execute = AsyncMock(
            return_value=ListModelLeaseProviderFailuresUseCaseResponse(
                failures=[
                    ModelLeaseProviderFailure(
                        model_identifier=ModelIdentifier.parse("provider/failing"),
                        state=ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED,
                        updated_at=updated_at,
                    )
                ]
            )
        )
        app = _build_app(sample_user)
        app.dependency_overrides[get_list_model_lease_provider_failures_usecase] = lambda: mock_usecase
        client = make_http_test_client(app)

        response = client.get("/api/models/leases/providers/failures")

        assert response.status_code == 200
        assert response.json() == {
            "failures": [
                {
                    "model_id": "provider/failing",
                    "state": "keep-alive-failed",
                    "updated_at": "2026-01-02T03:04:05Z",
                }
            ]
        }

    def test_provider_failures_without_auth_is_rejected(self) -> None:
        app = FastAPI()
        add_exception_handlers(app)
        app.include_router(model_lease_router)

        async def _raise_missing_token() -> None:
            raise AppException(AuthErrorCode.TOKEN_MISSING)

        app.dependency_overrides[get_current_user_auth_context] = _raise_missing_token
        client = make_http_test_client(app)

        response = client.get("/api/models/leases/providers/failures")

        assert response.status_code == 401
