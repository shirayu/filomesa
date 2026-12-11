"""Tests for RefreshSession domain entity."""

import uuid
from datetime import UTC, datetime, timedelta

from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.value_objects.refresh_token import RefreshTokenHash


def _make_session(**kwargs: object) -> RefreshSession:
    defaults: dict[str, object] = {
        "user_id": uuid.uuid4(),
        "token_hash": RefreshTokenHash.validate("a" * 64),
        "token_family_id": uuid.uuid4(),
        "expires_at": datetime.now(UTC) + timedelta(days=7),
    }
    defaults.update(kwargs)
    return RefreshSession.model_validate(defaults)


class TestRefreshSessionIsActive:
    def test_active_session_returns_true(self) -> None:
        session = _make_session()
        assert session.is_active() is True

    def test_expired_session_returns_false(self) -> None:
        session = _make_session(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        assert session.is_active() is False

    def test_revoked_session_returns_false(self) -> None:
        session = _make_session()
        session.revoke()
        assert session.is_active() is False

    def test_is_active_uses_provided_now(self) -> None:
        future = datetime.now(UTC) + timedelta(days=10)
        session = _make_session(expires_at=datetime.now(UTC) + timedelta(days=5))
        assert session.is_active(now=future) is False


class TestRefreshSessionRevoke:
    def test_revoke_without_argument_sets_revoked_at(self) -> None:
        session = _make_session()
        assert session.revoked_at is None
        before = datetime.now(UTC)
        result = session.revoke()
        after = datetime.now(UTC)
        assert result is session
        assert session.revoked_at is not None
        assert before <= session.revoked_at <= after

    def test_revoke_with_explicit_time_uses_it(self) -> None:
        explicit_time = datetime(2025, 1, 1, tzinfo=UTC)
        session = _make_session()
        session.revoke(revoked_at=explicit_time)
        assert session.revoked_at == explicit_time
