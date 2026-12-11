"""Tests for model lease use case dependency providers."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.presentation.dependencies import model_lease_usecase_dependencies as model_lease_deps


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider_name", "usecase_name"),
    [
        ("get_acquire_model_lease_usecase", "AcquireModelLeaseUseCase"),
        ("get_renew_model_lease_usecase", "RenewModelLeaseUseCase"),
        ("get_release_model_lease_usecase", "ReleaseModelLeaseUseCase"),
        ("get_release_all_model_leases_usecase", "ReleaseAllModelLeasesUseCase"),
        ("get_list_model_leases_usecase", "ListModelLeasesUseCase"),
        (
            "get_list_model_lease_provider_failures_usecase",
            "ListModelLeaseProviderFailuresUseCase",
        ),
    ],
)
async def test_model_lease_usecase_provider_wires_uow(
    monkeypatch: pytest.MonkeyPatch,
    provider_name: str,
    usecase_name: str,
) -> None:
    """Each provider should construct the intended use case with the supplied Unit of Work."""
    usecase_constructor = MagicMock(return_value=object())
    monkeypatch.setattr(model_lease_deps, usecase_name, usecase_constructor)
    uow = SqlAlchemyUnitOfWork(lambda: pytest.fail("The dependency provider must not create a session"))

    provider = getattr(model_lease_deps, provider_name)
    usecase = await provider(uow)

    usecase_constructor.assert_called_once_with(uow)
    assert usecase is usecase_constructor.return_value
