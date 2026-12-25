"""Unit of Work repository accessors for model leases."""

from __future__ import annotations

from typing import cast

from filomesa.domain.repositories.model_lease_repository import (
    ModelLeaseAcquireRepositoryInterface,
    ModelLeaseCleanupRepositoryInterface,
    ModelLeaseListRepositoryInterface,
    ModelLeaseProviderFailureRepositoryInterface,
    ModelLeaseQueryRepositoryInterface,
    ModelLeaseReleaseAllRepositoryInterface,
    ModelLeaseReleaseRepositoryInterface,
    ModelLeaseRenewRepositoryInterface,
    ModelLeaseRepositoryInterface,
    ModelLeaseSchedulerQueryRepositoryInterface,
)
from filomesa.domain.services.model_lease_coordination import ModelLeaseCoordinationInterface
from filomesa.infrastructure.database.unit_of_work_active_repositories import ActiveRepositories


class ModelLeaseRepositoryAccessMixin:
    """Expose model lease capabilities from the active repository bundle."""

    _repositories: ActiveRepositories | None

    @property
    def _model_lease_repos(self) -> ActiveRepositories:
        return cast(ActiveRepositories, self._repositories)

    @property
    def model_lease(self) -> ModelLeaseRepositoryInterface:
        return self._model_lease_repos.model_lease

    @property
    def model_lease_query(self) -> ModelLeaseQueryRepositoryInterface:
        return self._model_lease_repos.model_lease

    @property
    def model_lease_acquire(self) -> ModelLeaseAcquireRepositoryInterface:
        return self._model_lease_repos.model_lease

    @property
    def model_lease_renew(self) -> ModelLeaseRenewRepositoryInterface:
        return self._model_lease_repos.model_lease

    @property
    def model_lease_release(self) -> ModelLeaseReleaseRepositoryInterface:
        return self._model_lease_repos.model_lease

    @property
    def model_lease_release_all(self) -> ModelLeaseReleaseAllRepositoryInterface:
        return self._model_lease_repos.model_lease

    @property
    def model_lease_list(self) -> ModelLeaseListRepositoryInterface:
        return self._model_lease_repos.model_lease

    @property
    def model_lease_scheduler_query(self) -> ModelLeaseSchedulerQueryRepositoryInterface:
        return self._model_lease_repos.model_lease

    @property
    def model_lease_cleanup(self) -> ModelLeaseCleanupRepositoryInterface:
        return self._model_lease_repos.model_lease

    @property
    def model_lease_coordination(self) -> ModelLeaseCoordinationInterface:
        return self._model_lease_repos.model_lease_coordination

    @property
    def model_lease_provider_failure(self) -> ModelLeaseProviderFailureRepositoryInterface:
        return self._model_lease_repos.model_lease
