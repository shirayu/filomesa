"""Unit of Work wiring for installation lifecycle state."""

from typing import Any, cast

from filomesa.infrastructure.database.unit_of_work_active_repositories import ActiveRepositories


class InstallationRepositoryAccessMixin:
    """Expose the installation repository from the active repository bundle."""

    @property
    def installation(self):
        return cast(ActiveRepositories, cast(Any, self)._repos).installation


__all__ = ["InstallationRepositoryAccessMixin"]
