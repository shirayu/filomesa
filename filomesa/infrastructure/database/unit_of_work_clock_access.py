"""Unit of Work access for the database server clock."""

from typing import cast

from filomesa.domain.repositories.database_clock import DatabaseClockInterface
from filomesa.infrastructure.database.unit_of_work_active_repositories import ActiveRepositories


class UnitOfWorkClockAccessMixin:
    """Expose the database clock repository from the active bundle."""

    _repositories: ActiveRepositories | None

    @property
    def database_clock(self) -> DatabaseClockInterface:
        return cast(ActiveRepositories, self._repositories).database_clock
