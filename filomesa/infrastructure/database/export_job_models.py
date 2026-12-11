"""SQLModel table for durable whole-account export jobs."""

from datetime import datetime
from typing import ClassVar
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, Column, DateTime, Index, Text, text
from sqlmodel import Field, SQLModel

from filomesa.domain.value_objects.identifiers import ByteSize, UserId


class ExportJobModel(SQLModel, table=True):
    __tablename__: ClassVar[str] = "export_jobs"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'cancel_requested', 'cancelled', 'done', 'failed')",
            name="ck_export_jobs_status",
        ),
        CheckConstraint(
            "error IS NULL OR error IN ('processing_failed', 'shutdown_interrupted', 'total_size_limit_reached')",
            name="ck_export_jobs_error",
        ),
        CheckConstraint("retention_seconds > 0", name="ck_export_jobs_retention_positive"),
        CheckConstraint("archive_size_limit_bytes > 0", name="ck_export_jobs_size_positive"),
        CheckConstraint(
            "(status = 'pending' AND heartbeat_at IS NULL AND completed_at IS NULL AND error IS NULL "
            "AND storage_key IS NULL AND expires_at IS NULL) OR "
            "(status = 'running' AND heartbeat_at IS NOT NULL AND completed_at IS NULL AND error IS NULL "
            "AND storage_key IS NULL AND expires_at IS NULL) OR "
            "(status = 'cancel_requested' AND completed_at IS NULL AND error IS NULL "
            "AND storage_key IS NULL AND expires_at IS NULL) OR "
            "(status = 'cancelled' AND completed_at IS NOT NULL AND expires_at IS NOT NULL "
            "AND heartbeat_at IS NULL AND error IS NULL AND storage_key IS NULL) OR "
            "(status = 'done' AND completed_at IS NOT NULL AND expires_at IS NOT NULL AND storage_key IS NOT NULL "
            "AND (error IS NULL OR error = 'total_size_limit_reached')) OR "
            "(status = 'failed' AND completed_at IS NOT NULL AND expires_at IS NOT NULL AND storage_key IS NULL "
            "AND error IN ('processing_failed', 'shutdown_interrupted'))",
            name="ck_export_jobs_state_shape",
        ),
        Index("ix_export_jobs_status_heartbeat", "status", "heartbeat_at"),
        Index("ix_export_jobs_expires_at", "expires_at"),
        Index(
            "uq_export_jobs_active_user",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'running', 'cancel_requested')"),
        ),
    )

    id: UUID = Field(primary_key=True)
    user_id: UserId = Field(foreign_key="users.id", index=True)
    status: str = Field(default="pending", sa_column=Column(Text, nullable=False, server_default=text("'pending'")))
    created_at: datetime = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")),
    )
    heartbeat_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True), nullable=True))
    completed_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True), nullable=True))
    error: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    storage_key: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    expires_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True), nullable=True))
    retention_seconds: int
    archive_size_limit_bytes: ByteSize = Field(sa_column=Column(BigInteger, nullable=False))
