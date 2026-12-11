"""Unit of Work access for expired browser-check cleanup."""

from typing import cast

from filomesa.domain.repositories.expired_browser_check_user import (
    ExpiredBrowserCheckUserRepositoryInterface,
)
from filomesa.infrastructure.database.unit_of_work_active_repositories import ActiveRepositories


class ExpiredBrowserCheckUserAccessMixin:
    """Expose the cleanup-specific repository without the aggregate interface."""

    _repositories: ActiveRepositories | None

    @property
    def expired_browser_check_user(self) -> ExpiredBrowserCheckUserRepositoryInterface:
        return cast(ActiveRepositories, self._repositories).expired_browser_check_user
