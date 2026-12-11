"""Shared helpers for unit tests."""

from collections.abc import Callable
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import Request

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.user_role import UserRole

SampleUserFactory = Callable[..., User]


def make_request(state: object) -> Request:
    """Create a real Request with the supplied application state."""
    app = SimpleNamespace(state=state)
    return Request({"type": "http", "app": app})


@pytest.fixture
def sample_user_factory() -> SampleUserFactory:
    """Create domain users with stable defaults for unit tests."""

    def factory(
        *,
        user_id: UserId | None = UUID("00000000-0000-0000-0000-000000000001"),
        username: str = "testuser",
        email: str | None = "test@example.com",
        role: UserRole = UserRole.USER,
        is_active: bool = True,
        token_version: int = 0,
        created_at: datetime | None = None,
        expires_at: datetime | None = None,
    ) -> User:
        return User(
            id=user_id,
            username=username,
            email=email,
            role=role,
            is_active=is_active,
            token_version=token_version,
            created_at=created_at or datetime.now(UTC),
            expires_at=expires_at,
        )

    return factory


@pytest.fixture
def sample_user(sample_user_factory: SampleUserFactory) -> User:
    """Sample domain user for unit tests."""
    return sample_user_factory()
