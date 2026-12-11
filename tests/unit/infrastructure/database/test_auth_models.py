"""Unit tests for auth_models.py uncovered branches."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from filomesa.infrastructure.database.auth_models import RefreshSession, _ensure_utc_timezone

_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
_FAMILY_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")


class TestEnsureUtcTimezone:
    def test_converts_naive_datetime_to_utc(self) -> None:
        """_ensure_utc_timezone should convert naive datetime fields to UTC-aware."""
        session = RefreshSession(
            user_id=_USER_ID,
            token_hash="a" * 64,
            token_family_id=_FAMILY_ID,
            expires_at=datetime(2030, 1, 1, 0, 0, 0),  # naive
            created_at=datetime(2025, 1, 1, 12, 0, 0),  # naive
        )

        _ensure_utc_timezone(session, None)

        assert session.expires_at.tzinfo == UTC
        assert session.created_at.tzinfo == UTC

    def test_leaves_aware_datetime_unchanged(self) -> None:
        """_ensure_utc_timezone should not modify already-aware datetime fields."""
        aware_dt = datetime(2030, 1, 1, 0, 0, 0, tzinfo=UTC)
        session = RefreshSession(
            user_id=_USER_ID,
            token_hash="b" * 64,
            token_family_id=_FAMILY_ID,
            expires_at=aware_dt,
        )

        _ensure_utc_timezone(session, None)

        assert session.expires_at == aware_dt
