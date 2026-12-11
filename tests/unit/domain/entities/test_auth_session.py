"""Tests for auth session entity behavior."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash


def _hash(seed: int) -> AuthSessionTokenHash:
    return AuthSessionTokenHash.validate(f"{seed:064x}")


def test_auth_session_active_expired_and_revoked_states() -> None:
    """AuthSession should centralize active/expired/revoked checks."""
    now = datetime.now(UTC)
    session = AuthSession(user_id=uuid4(), token_hash=_hash(1), expires_at=now + timedelta(minutes=5))

    assert session.is_active(now) is True
    assert session.is_expired(now) is False
    assert session.is_revoked() is False

    session.revoke(now)

    assert session.is_active(now) is False
    assert session.is_revoked() is True


def test_auth_session_expires_at_boundary_is_inactive() -> None:
    """Auth sessions are invalid at and after expires_at."""
    now = datetime.now(UTC)
    session = AuthSession(user_id=uuid4(), token_hash=_hash(3), expires_at=now)

    assert session.is_expired(now) is True
    assert session.is_active(now) is False


def test_auth_session_is_expired_without_argument_uses_current_time() -> None:
    """is_expired should obtain the current time when the caller omits it."""
    before = datetime.now(UTC)
    session = AuthSession(user_id=uuid4(), token_hash=_hash(4), expires_at=before)
    after = datetime.now(UTC)

    assert before <= session.expires_at <= after
    assert session.is_expired() is True


def test_auth_session_revoke_without_argument_sets_timestamp_and_returns_self() -> None:
    """revoke should set its default timestamp and retain fluent identity."""
    session = AuthSession(user_id=uuid4(), token_hash=_hash(5), expires_at=datetime.now(UTC) + timedelta(minutes=5))
    before = datetime.now(UTC)

    result = session.revoke()

    after = datetime.now(UTC)
    assert result is session
    assert session.revoked_at is not None
    assert before <= session.revoked_at <= after


def test_auth_session_mark_seen_is_explicit() -> None:
    """last_seen_at should change only when caller explicitly records an observation."""
    now = datetime.now(UTC)
    session = AuthSession(user_id=uuid4(), token_hash=_hash(2), expires_at=now + timedelta(minutes=5))

    assert session.last_seen_at is None

    session.mark_seen(now)

    assert session.last_seen_at == now


def test_auth_session_mark_seen_without_argument_sets_timestamp_and_returns_self() -> None:
    """mark_seen should set its default timestamp and retain fluent identity."""
    session = AuthSession(user_id=uuid4(), token_hash=_hash(6), expires_at=datetime.now(UTC) + timedelta(minutes=5))
    before = datetime.now(UTC)

    result = session.mark_seen()

    after = datetime.now(UTC)
    assert result is session
    assert session.last_seen_at is not None
    assert before <= session.last_seen_at <= after


def test_auth_session_last_seen_write_interval_has_sixty_second_boundary() -> None:
    baseline = datetime(2026, 1, 2, tzinfo=UTC)
    session = AuthSession(
        user_id=uuid4(),
        token_hash=_hash(7),
        expires_at=baseline + timedelta(minutes=5),
        last_seen_at=baseline,
    )

    assert session.should_persist_last_seen(baseline + timedelta(seconds=59, milliseconds=999)) is False
    assert session.should_persist_last_seen(baseline + timedelta(seconds=60)) is True
