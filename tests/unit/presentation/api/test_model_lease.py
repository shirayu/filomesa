"""Tests for the model lease API endpoints.

Verifies the API boundary contract:
the authenticated user's ID always comes from ``get_current_user`` (never the request body),
and each endpoint forwards the wire-level fields to the correct use case request.
"""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import (
    ModelLease,
    ModelLeaseControl,
    ModelLeaseProviderFailure,
    ModelLeaseProviderFailureState,
)
from filomesa.presentation.api.model_lease import (
    acquire_model_lease,
    list_model_lease_provider_failures,
    list_model_leases,
    release_all_model_leases,
    release_model_lease,
    renew_model_lease,
)
from filomesa.presentation.schemas.requests.model_lease import AcquireModelLeaseRequest, ReleaseAllModelLeasesRequest
from filomesa.usecase.model_lease import (
    AcquireModelLeaseUseCase,
    AcquireModelLeaseUseCaseRequest,
    AcquireModelLeaseUseCaseResponse,
    ListModelLeaseProviderFailuresUseCase,
    ListModelLeaseProviderFailuresUseCaseRequest,
    ListModelLeaseProviderFailuresUseCaseResponse,
    ListModelLeasesUseCase,
    ListModelLeasesUseCaseRequest,
    ListModelLeasesUseCaseResponse,
    ReleaseAllModelLeasesUseCase,
    ReleaseAllModelLeasesUseCaseRequest,
    ReleaseAllModelLeasesUseCaseResponse,
    ReleaseModelLeaseUseCase,
    ReleaseModelLeaseUseCaseRequest,
    ReleaseModelLeaseUseCaseResponse,
    RenewModelLeaseUseCase,
    RenewModelLeaseUseCaseRequest,
    RenewModelLeaseUseCaseResponse,
)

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


class TestAcquireModelLeaseEndpoint:
    @pytest.fixture
    def mock_usecase(self) -> AsyncMock:
        return AsyncMock(spec=AcquireModelLeaseUseCase)

    @pytest.mark.asyncio
    async def test_forwards_authenticated_user_id_and_wire_fields(
        self, mock_usecase: AsyncMock, sample_user: User
    ) -> None:
        assert sample_user.id is not None
        mock_usecase.execute.return_value = AcquireModelLeaseUseCaseResponse(lease=_lease(sample_user.id))
        request_schema = AcquireModelLeaseRequest(model_id="mixtral", owner_id=_OWNER_ID, command_id=_COMMAND_ID)

        response = await acquire_model_lease(request_schema, sample_user, mock_usecase)

        assert response.lease_id == _LEASE_ID
        assert response.model_id == "mixtral"
        assert response.owner_id == _OWNER_ID
        assert response.expires_at == _EXPIRES_AT
        mock_usecase.execute.assert_awaited_once()
        usecase_request = mock_usecase.execute.await_args[0][0]
        assert isinstance(usecase_request, AcquireModelLeaseUseCaseRequest)
        assert usecase_request.user_id == sample_user.id
        assert usecase_request.model_identifier == ModelIdentifier.parse("mixtral")
        assert usecase_request.owner_id == _OWNER_ID
        assert usecase_request.command_id == _COMMAND_ID

    @pytest.mark.asyncio
    async def test_rejects_invalid_model_id_before_usecase(self, mock_usecase: AsyncMock, sample_user: User) -> None:
        request_schema = AcquireModelLeaseRequest(model_id="provider/", owner_id=_OWNER_ID, command_id=_COMMAND_ID)

        with pytest.raises(AppException) as exc_info:
            await acquire_model_lease(request_schema, sample_user, mock_usecase)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
        assert exc_info.value.context == {"field": "model_id"}
        mock_usecase.execute.assert_not_awaited()

    def test_request_schema_has_no_user_identity_field(self) -> None:
        assert "user_id" not in AcquireModelLeaseRequest.model_fields


class TestRenewModelLeaseEndpoint:
    @pytest.fixture
    def mock_usecase(self) -> AsyncMock:
        return AsyncMock(spec=RenewModelLeaseUseCase)

    @pytest.mark.asyncio
    async def test_forwards_authenticated_user_id_and_wire_fields(
        self, mock_usecase: AsyncMock, sample_user: User
    ) -> None:
        assert sample_user.id is not None
        mock_usecase.execute.return_value = RenewModelLeaseUseCaseResponse(lease=_lease(sample_user.id))

        response = await renew_model_lease(_LEASE_ID, "mixtral", _OWNER_ID, sample_user, mock_usecase)

        assert response.lease_id == _LEASE_ID
        mock_usecase.execute.assert_awaited_once()
        usecase_request = mock_usecase.execute.await_args[0][0]
        assert isinstance(usecase_request, RenewModelLeaseUseCaseRequest)
        assert usecase_request.user_id == sample_user.id
        assert usecase_request.lease_id == _LEASE_ID
        assert usecase_request.model_identifier == ModelIdentifier.parse("mixtral")
        assert usecase_request.owner_id == _OWNER_ID

    @pytest.mark.asyncio
    async def test_rejects_invalid_model_id_before_usecase(self, mock_usecase: AsyncMock, sample_user: User) -> None:
        with pytest.raises(AppException) as exc_info:
            await renew_model_lease(_LEASE_ID, "provider/", _OWNER_ID, sample_user, mock_usecase)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
        mock_usecase.execute.assert_not_awaited()


class TestReleaseModelLeaseEndpoint:
    @pytest.fixture
    def mock_usecase(self) -> AsyncMock:
        return AsyncMock(spec=ReleaseModelLeaseUseCase)

    @pytest.mark.asyncio
    async def test_forwards_authenticated_user_id_and_wire_fields(
        self, mock_usecase: AsyncMock, sample_user: User
    ) -> None:
        assert sample_user.id is not None
        mock_usecase.execute.return_value = ReleaseModelLeaseUseCaseResponse(released=True)

        response = await release_model_lease(_LEASE_ID, "mixtral", _OWNER_ID, sample_user, mock_usecase)

        assert response.released is True
        mock_usecase.execute.assert_awaited_once()
        usecase_request = mock_usecase.execute.await_args[0][0]
        assert isinstance(usecase_request, ReleaseModelLeaseUseCaseRequest)
        assert usecase_request.user_id == sample_user.id
        assert usecase_request.lease_id == _LEASE_ID
        assert usecase_request.model_identifier == ModelIdentifier.parse("mixtral")
        assert usecase_request.owner_id == _OWNER_ID

    @pytest.mark.asyncio
    async def test_stale_release_returns_released_false(self, mock_usecase: AsyncMock, sample_user: User) -> None:
        mock_usecase.execute.return_value = ReleaseModelLeaseUseCaseResponse(released=False)

        response = await release_model_lease(_LEASE_ID, "mixtral", _OWNER_ID, sample_user, mock_usecase)

        assert response.released is False


class TestReleaseAllModelLeasesEndpoint:
    @pytest.fixture
    def mock_usecase(self) -> AsyncMock:
        return AsyncMock(spec=ReleaseAllModelLeasesUseCase)

    @pytest.mark.asyncio
    async def test_forwards_authenticated_user_and_revision(self, mock_usecase: AsyncMock, sample_user: User) -> None:
        assert sample_user.id is not None
        model = ModelIdentifier.parse("mixtral")
        mock_usecase.execute.return_value = ReleaseAllModelLeasesUseCaseResponse(
            released_count=2,
            control=ModelLeaseControl(user_id=sample_user.id, model_identifier=model, control_revision=2),
        )

        response = await release_all_model_leases(
            ReleaseAllModelLeasesRequest(model_id="mixtral", expected_control_revision=1),
            sample_user,
            mock_usecase,
        )

        assert response.model_id == "mixtral"
        assert response.released_count == 2
        assert response.control_revision == 2
        request = mock_usecase.execute.await_args[0][0]
        assert isinstance(request, ReleaseAllModelLeasesUseCaseRequest)
        assert request.user_id == sample_user.id
        assert request.model_identifier == model
        assert request.expected_control_revision == 1


class TestListModelLeasesEndpoint:
    @pytest.fixture
    def mock_usecase(self) -> AsyncMock:
        return AsyncMock(spec=ListModelLeasesUseCase)

    @pytest.mark.asyncio
    async def test_lists_only_authenticated_users_leases(self, mock_usecase: AsyncMock, sample_user: User) -> None:
        assert sample_user.id is not None
        mock_usecase.execute.return_value = ListModelLeasesUseCaseResponse(leases=[_lease(sample_user.id)], controls=[])

        response = await list_model_leases(sample_user, mock_usecase)

        assert len(response.leases) == 1
        assert response.leases[0].lease_id == _LEASE_ID
        mock_usecase.execute.assert_awaited_once()
        usecase_request = mock_usecase.execute.await_args[0][0]
        assert isinstance(usecase_request, ListModelLeasesUseCaseRequest)
        assert usecase_request.user_id == sample_user.id

    @pytest.mark.asyncio
    async def test_empty_list_when_no_active_leases(self, mock_usecase: AsyncMock, sample_user: User) -> None:
        mock_usecase.execute.return_value = ListModelLeasesUseCaseResponse(leases=[], controls=[])

        response = await list_model_leases(sample_user, mock_usecase)

        assert response.leases == []


class TestListModelLeaseProviderFailuresEndpoint:
    @pytest.mark.asyncio
    async def test_projects_all_provider_failure_fields(self, sample_user: User) -> None:
        mock_usecase = AsyncMock(spec=ListModelLeaseProviderFailuresUseCase)
        first_updated_at = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
        second_updated_at = datetime(2026, 1, 2, 4, 5, 6, tzinfo=UTC)
        mock_usecase.execute.return_value = ListModelLeaseProviderFailuresUseCaseResponse(
            failures=[
                ModelLeaseProviderFailure(
                    model_identifier=ModelIdentifier.parse("provider/first"),
                    state=ModelLeaseProviderFailureState.LOAD_FAILED,
                    updated_at=first_updated_at,
                ),
                ModelLeaseProviderFailure(
                    model_identifier=ModelIdentifier.parse("provider/second"),
                    state=ModelLeaseProviderFailureState.RETRY_PENDING,
                    updated_at=second_updated_at,
                ),
            ]
        )

        response = await list_model_lease_provider_failures(sample_user, mock_usecase)

        assert [failure.model_dump() for failure in response.failures] == [
            {
                "model_id": "provider/first",
                "state": ModelLeaseProviderFailureState.LOAD_FAILED,
                "updated_at": first_updated_at,
            },
            {
                "model_id": "provider/second",
                "state": ModelLeaseProviderFailureState.RETRY_PENDING,
                "updated_at": second_updated_at,
            },
        ]
        mock_usecase.execute.assert_awaited_once()
        usecase_request = mock_usecase.execute.await_args.args[0]
        assert isinstance(usecase_request, ListModelLeaseProviderFailuresUseCaseRequest)
        assert usecase_request.model_dump() == {}
