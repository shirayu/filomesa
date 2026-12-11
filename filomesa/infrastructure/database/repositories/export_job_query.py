"""History queries for durable whole-account export jobs."""

from typing import Any, cast

from pydantic import TypeAdapter
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.export_job import ExportJobOutcomeCode, ExportJobRecord, ExportJobStatus
from filomesa.domain.value_objects.identifiers import ExportJobId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.database.export_job_models import ExportJobModel

_ID = cast(Any, ExportJobModel.id)
_USER_ID = cast(Any, ExportJobModel.user_id)
_STATUS = cast(Any, ExportJobModel.status)
_CREATED_AT = cast(Any, ExportJobModel.created_at)
_STORAGE_KEY = cast(Any, ExportJobModel.storage_key)
_EXPIRES_AT = cast(Any, ExportJobModel.expires_at)
_STORAGE_KEY_ADAPTER = TypeAdapter(MediaObjectKey)


def to_record(model: ExportJobModel) -> ExportJobRecord:
    return ExportJobRecord(
        id=model.id,
        user_id=model.user_id,
        status=ExportJobStatus(model.status),
        created_at=model.created_at,
        heartbeat_at=model.heartbeat_at,
        completed_at=model.completed_at,
        error=ExportJobOutcomeCode(model.error) if model.error else None,
        storage_key=_STORAGE_KEY_ADAPTER.validate_python(model.storage_key) if model.storage_key else None,
        expires_at=model.expires_at,
        retention_seconds=model.retention_seconds,
        archive_size_limit_bytes=model.archive_size_limit_bytes,
    )


class ExportJobRepositoryQueryMixin:
    _session: AsyncSession

    async def get_job(self, job_id: ExportJobId, user_id: UserId) -> ExportJobRecord | None:
        model = (
            await self._session.execute(select(ExportJobModel).where(_ID == job_id, _USER_ID == user_id))
        ).scalar_one_or_none()
        return to_record(model) if model is not None else None

    async def list_jobs(self, user_id: UserId, *, offset: int, limit: int) -> list[ExportJobRecord]:
        active_statuses = (
            ExportJobStatus.PENDING.value,
            ExportJobStatus.RUNNING.value,
            ExportJobStatus.CANCEL_REQUESTED.value,
        )
        active_order = case((_STATUS.in_(active_statuses), 0), else_=1)
        models = (
            (
                await self._session.execute(
                    select(ExportJobModel)
                    .where(
                        _USER_ID == user_id,
                        (_EXPIRES_AT.is_(None)) | (_EXPIRES_AT > func.now()),
                    )
                    .order_by(active_order, _CREATED_AT.desc(), _ID.desc())
                    .offset(offset)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [to_record(model) for model in models]

    async def count_jobs(self, user_id: UserId) -> int:
        result = await self._session.execute(
            select(func.count())
            .select_from(ExportJobModel)
            .where(
                _USER_ID == user_id,
                (_EXPIRES_AT.is_(None)) | (_EXPIRES_AT > func.now()),
            )
        )
        return result.scalar_one()

    async def list_expired_jobs(self, limit: int) -> list[ExportJobRecord]:
        models = (
            (
                await self._session.execute(
                    select(ExportJobModel)
                    .where(
                        _STATUS.in_(
                            (
                                ExportJobStatus.CANCELLED.value,
                                ExportJobStatus.DONE.value,
                                ExportJobStatus.FAILED.value,
                            )
                        ),
                        _EXPIRES_AT <= func.now(),
                    )
                    .order_by(_EXPIRES_AT, _ID)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [to_record(model) for model in models]

    async def list_cancel_requested_jobs(self, limit: int) -> list[ExportJobRecord]:
        models = (
            (
                await self._session.execute(
                    select(ExportJobModel)
                    .where(_STATUS == ExportJobStatus.CANCEL_REQUESTED.value)
                    .order_by(_CREATED_AT, _ID)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [to_record(model) for model in models]
