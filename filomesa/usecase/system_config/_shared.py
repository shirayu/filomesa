"""Shared read/persist helpers for region-scoped system config update use cases."""

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.system_config import SystemConfig


async def load_current_config(uow: UnitOfWorkInterface) -> SystemConfig:
    try:
        current_config = await uow.system_config.get()
    except Exception as exc:  # noqa: BLE001 - repository errors mapped to AppException
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "failed to load system configuration") from exc
    return current_config if current_config is not None else SystemConfig()


async def persist_config(uow: UnitOfWorkInterface, config: SystemConfig) -> SystemConfig:
    try:
        updated_config = await uow.system_config.upsert(config)
    except Exception as exc:  # noqa: BLE001 - repository errors mapped to AppException
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "failed to persist system configuration") from exc
    await uow.commit()
    return updated_config
