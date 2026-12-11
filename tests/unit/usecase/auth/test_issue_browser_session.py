"""Tests for common browser session admission and persistence."""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.user_by_id_query import UserByIdQueryRepositoryInterface
from filomesa.usecase.auth.issue_browser_session import IssueBrowserSessionUseCase, IssueBrowserSessionUseCaseRequest
from tests.unit.stubs.domain_services import create_stub_auth_session_token_domain_service
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _issuer(uow: StubUnitOfWork) -> IssueBrowserSessionUseCase:
    from filomesa.domain.services.refresh_token_service import RefreshTokenDomainService
    from filomesa.domain.value_objects.refresh_token import PlainRefreshToken, RefreshTokenHash

    refresh = MagicMock(spec=RefreshTokenDomainService)
    refresh.create_token_pair.return_value = (
        PlainRefreshToken.validate("r" * 43),
        RefreshTokenHash.validate("b" * 64),
    )
    return IssueBrowserSessionUseCase(
        uow,
        create_stub_auth_session_token_domain_service(),
        refresh,
        3600,
        86400,
    )


@pytest.mark.asyncio
async def test_session_issuer_admits_user_and_commits_session_family() -> None:
    uow = StubUnitOfWork()
    user = User(id=uuid4(), username="member", is_active=True)
    assert user.id is not None
    uow.user.add_user(user)

    result = await _issuer(uow).execute(IssueBrowserSessionUseCaseRequest(user_id=user.id, user_agent="test browser"))

    assert result.user.id == user.id
    assert len(uow.auth_session.sessions) == 1
    assert len(uow.refresh_session.sessions) == 1
    assert len(uow.auth_session_device_info.device_infos) == 1
    uow.assert_committed()


@pytest.mark.asyncio
async def test_session_issuer_rechecks_inactive_user_inside_its_transaction() -> None:
    uow = StubUnitOfWork()
    user = User(id=uuid4(), username="inactive", is_active=False)
    assert user.id is not None
    uow.user.add_user(user)

    with pytest.raises(AppException) as exc_info:
        await _issuer(uow).execute(IssueBrowserSessionUseCaseRequest(user_id=user.id))

    assert exc_info.value.error_code == AuthErrorCode.USER_INACTIVE
    assert not uow.auth_session.sessions
    assert not uow.refresh_session.sessions
    uow.assert_not_committed()
    uow.assert_rolled_back()


@pytest.mark.asyncio
async def test_session_issuer_rejects_user_missing_inside_transaction(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = StubUnitOfWork()
    user_id = uuid4()
    monkeypatch.setattr(
        uow.user_by_id_query,
        "get_user_by_id_for_update",
        AsyncMock(spec=UserByIdQueryRepositoryInterface, return_value=None),
    )

    with pytest.raises(AppException) as exc_info:
        await _issuer(uow).execute(IssueBrowserSessionUseCaseRequest(user_id=user_id))

    assert exc_info.value.error_code == AuthErrorCode.USER_NOT_FOUND
    uow.assert_not_committed()
    uow.assert_rolled_back()
