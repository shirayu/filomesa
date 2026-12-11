"""Tests for the shared system-config load/persist error mapping."""

from __future__ import annotations

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.usecase.system_config._shared import load_current_config, persist_config
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class _FailingSystemConfigRepository:
    async def get(self) -> SystemConfig | None:
        raise RuntimeError("read failure")

    async def upsert(self, config: SystemConfig) -> SystemConfig:
        raise RuntimeError("write failure")


class _FailingUnitOfWork:
    @property
    def system_config(self) -> _FailingSystemConfigRepository:
        return _FailingSystemConfigRepository()

    async def commit(self) -> None:
        raise AssertionError("commit must not run when persist fails")


@pytest.mark.asyncio
async def test_load_current_config_returns_default_when_unset() -> None:
    uow = StubUnitOfWork()
    assert await load_current_config(uow) == SystemConfig()


@pytest.mark.asyncio
async def test_load_current_config_wraps_repository_errors() -> None:
    with pytest.raises(AppException) as exc_info:
        await load_current_config(_FailingUnitOfWork())  # pyright: ignore[reportArgumentType]  # structural fake, only get() is exercised
    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


@pytest.mark.asyncio
async def test_persist_config_wraps_repository_errors() -> None:
    with pytest.raises(AppException) as exc_info:
        await persist_config(_FailingUnitOfWork(), SystemConfig())  # pyright: ignore[reportArgumentType]  # structural fake, only upsert() is exercised
    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


@pytest.mark.asyncio
async def test_persist_config_commits_after_successful_upsert() -> None:
    uow = StubUnitOfWork()
    config = SystemConfig()

    result = await persist_config(uow, config)

    assert result == config
    assert await uow.system_config.get() == config
