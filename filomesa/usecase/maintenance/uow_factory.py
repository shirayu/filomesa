"""Factories for invocation-scoped maintenance Unit of Work instances."""

from collections.abc import Callable

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface

MaintenanceUnitOfWorkFactory = Callable[[], UnitOfWorkInterface]

__all__ = ["MaintenanceUnitOfWorkFactory"]
