"""Admin media persistence models."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import ClassVar

from sqlalchemy import Column, Enum, Index, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from filomesa.domain.value_objects.admin_media import AdminMediaScanRunStatus
from filomesa.domain.value_objects.identifiers import ScanRunId, UserId
from filomesa.domain.value_objects.json_types import JsonObject
from filomesa.infrastructure.database.model_utils import ensure_utc_timezone as _ensure_utc_timezone
from filomesa.infrastructure.database.model_utils import utc_datetime_column as _utc_datetime_column


def _enum_values(members: type[StrEnum]) -> list[str]:
    return [member.value for member in members]


class AdminMediaScanRunModel(SQLModel, table=True):
    """Aggregate-only admin media scan run history."""

    __tablename__: ClassVar[str] = "admin_media_scan_runs"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name
    __table_args__ = (
        Index("idx_admin_media_scan_runs_created_id", "created_at", "id"),
        Index("idx_admin_media_scan_runs_actor_created", "actor_user_id", "created_at"),
        Index("idx_admin_media_scan_runs_status_created", "status", "created_at"),
    )

    id: ScanRunId = Field(primary_key=True)
    actor_user_id: UserId = Field(index=True, nullable=False)
    status: AdminMediaScanRunStatus = Field(
        sa_column=Column(Enum(AdminMediaScanRunStatus, values_callable=_enum_values), nullable=False)
    )
    criteria: JsonObject = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    summary: JsonObject | None = Field(default=None, sa_column=Column(JSONB, nullable=True))
    started_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    completed_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    error_message: str | None = Field(default=None, max_length=1000)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())


event.listen(AdminMediaScanRunModel, "load", _ensure_utc_timezone)
