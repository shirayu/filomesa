"""Runtime write epoch identity lookup without control-table access."""

from typing import cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import WriteEpochId


async def get_active_write_epoch_id(session: AsyncSession) -> WriteEpochId:
    write_epoch_id: WriteEpochId | None = cast(
        WriteEpochId | None,
        # lint: raw-sql-exempt - PostgreSQL SECURITY DEFINER function exposes the protected active write epoch.
        (await session.execute(text("SELECT current_runtime_write_epoch_id()"))).scalar_one_or_none(),
    )
    if write_epoch_id is None:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "No active runtime write epoch",
        )
    return write_epoch_id
