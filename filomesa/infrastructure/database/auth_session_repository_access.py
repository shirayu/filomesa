"""Unit of Work wiring for browser auth session capability repositories."""

from typing import Any, cast

from filomesa.domain.repositories.auth_session_repository import (
    AuthSessionActiveQueryRepositoryInterface,
    AuthSessionTargetRepositoryInterface,
)
from filomesa.domain.repositories.refresh_session_repository import RefreshSessionTargetRevokerRepositoryInterface
from filomesa.infrastructure.database.unit_of_work_active_repositories import ActiveRepositories


class AuthSessionRepositoryAccessMixin:
    """Expose narrow auth session capabilities without widening use-case dependencies."""

    @property
    def auth_session_active_query(self) -> AuthSessionActiveQueryRepositoryInterface:
        return cast(ActiveRepositories, cast(Any, self)._repos).auth_session

    @property
    def auth_session_target(self) -> AuthSessionTargetRepositoryInterface:
        return cast(ActiveRepositories, cast(Any, self)._repos).auth_session

    @property
    def refresh_session_target_revoker(self) -> RefreshSessionTargetRevokerRepositoryInterface:
        return cast(ActiveRepositories, cast(Any, self)._repos).refresh_session


__all__ = ["AuthSessionRepositoryAccessMixin"]
