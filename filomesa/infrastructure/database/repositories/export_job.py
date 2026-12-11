"""SQLAlchemy repository for atomic export-job state transitions."""

from typing import Any, cast

from sqlalchemy import delete, func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.export_job_repository import (
    ExportJobCancellationRecoveryRepositoryInterface,
    ExportJobCancellationRepositoryInterface,
    ExportJobCreatorRepositoryInterface,
    ExportJobDeletionRepositoryInterface,
    ExportJobLifecycleRepositoryInterface,
    ExportJobListRepositoryInterface,
    ExportJobQueryRepositoryInterface,
    ExportJobRecoveryRepositoryInterface,
)
from filomesa.domain.value_objects.export_job import (
    ExportJobOutcomeCode,
    ExportJobRecord,
    ExportJobStatus,
    NewExportJob,
)
from filomesa.domain.value_objects.identifiers import DurationSeconds, ExportJobId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.database.export_job_models import ExportJobModel
from filomesa.infrastructure.database.repositories.export_job_query import (
    ExportJobRepositoryQueryMixin,
    to_record,
)

_ID = cast(Any, ExportJobModel.id)
_USER_ID = cast(Any, ExportJobModel.user_id)
_STATUS = cast(Any, ExportJobModel.status)
_CREATED_AT = cast(Any, ExportJobModel.created_at)
_HEARTBEAT_AT = cast(Any, ExportJobModel.heartbeat_at)
_EXPIRES_AT = cast(Any, ExportJobModel.expires_at)
_RETENTION = cast(Any, ExportJobModel.retention_seconds)


class ExportJobRepositoryImpl(
    ExportJobRepositoryQueryMixin,
    ExportJobCreatorRepositoryInterface,
    ExportJobQueryRepositoryInterface,
    ExportJobLifecycleRepositoryInterface,
    ExportJobRecoveryRepositoryInterface,
    ExportJobListRepositoryInterface,
    ExportJobCancellationRepositoryInterface,
    ExportJobDeletionRepositoryInterface,
    ExportJobCancellationRecoveryRepositoryInterface,
):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_job(self, job: NewExportJob) -> ExportJobRecord:
        model = ExportJobModel(
            id=job.id,
            user_id=job.user_id,
            retention_seconds=job.retention_seconds,
            archive_size_limit_bytes=job.archive_size_limit_bytes,
        )
        self._session.add(model)
        try:
            await self._session.flush()
        except IntegrityError as error:
            if _has_constraint_name(error, "uq_export_jobs_active_user"):
                raise AppException(
                    ChatErrorCode.EXPORT_JOB_ACTIVE_CONFLICT,
                    "An active export job already exists",
                ) from error
            raise
        await self._session.refresh(model)
        return to_record(model)

    async def claim_job(self, job_id: ExportJobId) -> bool:
        result = await self._session.execute(
            update(ExportJobModel)
            .where(_ID == job_id, _STATUS == ExportJobStatus.PENDING.value)
            .values(status=ExportJobStatus.RUNNING.value, heartbeat_at=func.now())
        )
        return _affected_rows(result) == 1

    async def heartbeat_job(self, job_id: ExportJobId) -> bool:
        result = await self._session.execute(
            update(ExportJobModel)
            .where(_ID == job_id, _STATUS == ExportJobStatus.RUNNING.value)
            .values(heartbeat_at=func.now())
        )
        return _affected_rows(result) == 1

    async def request_cancel(self, job_id: ExportJobId, user_id: UserId) -> bool:
        result = await self._session.execute(
            update(ExportJobModel)
            .where(
                _ID == job_id,
                _USER_ID == user_id,
                _STATUS.in_((ExportJobStatus.PENDING.value, ExportJobStatus.RUNNING.value)),
            )
            .values(status=ExportJobStatus.CANCEL_REQUESTED.value)
        )
        return _affected_rows(result) == 1

    async def finalize_cancelled_job(self, job_id: ExportJobId) -> bool:
        result = await self._session.execute(
            update(ExportJobModel)
            .where(_ID == job_id, _STATUS == ExportJobStatus.CANCEL_REQUESTED.value)
            .values(
                status=ExportJobStatus.CANCELLED.value,
                heartbeat_at=None,
                completed_at=func.now(),
                expires_at=func.now() + func.make_interval(0, 0, 0, 0, 0, 0, _RETENTION),
                error=None,
                storage_key=None,
            )
        )
        return _affected_rows(result) == 1

    async def finish_job(
        self,
        job_id: ExportJobId,
        *,
        error: ExportJobOutcomeCode | None,
        storage_key: MediaObjectKey,
    ) -> bool:
        result = await self._session.execute(
            update(ExportJobModel)
            .where(_ID == job_id, _STATUS == ExportJobStatus.RUNNING.value)
            .values(
                status=ExportJobStatus.DONE.value,
                heartbeat_at=None,
                completed_at=func.now(),
                expires_at=func.now() + func.make_interval(0, 0, 0, 0, 0, 0, _RETENTION),
                error=error.value if error else None,
                storage_key=storage_key.to_wire_value(),
            )
        )
        return _affected_rows(result) == 1

    async def fail_running_job(self, job_id: ExportJobId, error: ExportJobOutcomeCode) -> bool:
        result = await self._session.execute(
            update(ExportJobModel)
            .where(_ID == job_id, _STATUS == ExportJobStatus.RUNNING.value)
            .values(
                status=ExportJobStatus.FAILED.value,
                heartbeat_at=None,
                completed_at=func.now(),
                expires_at=func.now() + func.make_interval(0, 0, 0, 0, 0, 0, _RETENTION),
                error=error.value,
                storage_key=None,
            )
        )
        return _affected_rows(result) == 1

    async def delete_expired_job(self, job_id: ExportJobId) -> bool:
        result = await self._session.execute(
            delete(ExportJobModel).where(
                _ID == job_id,
                _STATUS.in_(
                    (
                        ExportJobStatus.CANCELLED.value,
                        ExportJobStatus.DONE.value,
                        ExportJobStatus.FAILED.value,
                    )
                ),
                _EXPIRES_AT <= func.now(),
            )
        )
        return _affected_rows(result) == 1

    async def delete_terminal_job(self, job_id: ExportJobId, user_id: UserId) -> bool:
        result = await self._session.execute(
            delete(ExportJobModel).where(
                _ID == job_id,
                _USER_ID == user_id,
                _STATUS.in_(
                    (
                        ExportJobStatus.CANCELLED.value,
                        ExportJobStatus.DONE.value,
                        ExportJobStatus.FAILED.value,
                    )
                ),
                (_EXPIRES_AT.is_(None)) | (_EXPIRES_AT > func.now()),
            )
        )
        return _affected_rows(result) == 1

    async def fail_pending_job(self, job_id: ExportJobId, error: ExportJobOutcomeCode) -> bool:
        result = await self._session.execute(
            update(ExportJobModel)
            .where(_ID == job_id, _STATUS == ExportJobStatus.PENDING.value)
            .values(
                status=ExportJobStatus.FAILED.value,
                completed_at=func.now(),
                expires_at=func.now() + func.make_interval(0, 0, 0, 0, 0, 0, _RETENTION),
                error=error.value,
                storage_key=None,
            )
        )
        return _affected_rows(result) == 1

    async def reconcile_job(self, job_id: ExportJobId, stale_after_seconds: DurationSeconds) -> bool:
        stale = func.now() - func.make_interval(0, 0, 0, 0, 0, 0, stale_after_seconds)
        result = await self._session.execute(
            update(ExportJobModel)
            .where(
                _ID == job_id,
                ((_STATUS == ExportJobStatus.PENDING.value) & (_CREATED_AT <= stale))
                | ((_STATUS == ExportJobStatus.RUNNING.value) & (_HEARTBEAT_AT <= stale)),
            )
            .values(
                status=ExportJobStatus.FAILED.value,
                heartbeat_at=None,
                completed_at=func.now(),
                expires_at=func.now() + func.make_interval(0, 0, 0, 0, 0, 0, _RETENTION),
                error=ExportJobOutcomeCode.PROCESSING_FAILED.value,
                storage_key=None,
            )
        )
        return _affected_rows(result) == 1

    async def reconcile_stale_jobs(self, stale_after_seconds: DurationSeconds) -> int:
        stale = func.now() - func.make_interval(0, 0, 0, 0, 0, 0, stale_after_seconds)
        result = await self._session.execute(
            update(ExportJobModel)
            .where(
                ((_STATUS == ExportJobStatus.PENDING.value) & (_CREATED_AT <= stale))
                | ((_STATUS == ExportJobStatus.RUNNING.value) & (_HEARTBEAT_AT <= stale)),
            )
            .values(
                status=ExportJobStatus.FAILED.value,
                heartbeat_at=None,
                completed_at=func.now(),
                expires_at=func.now() + func.make_interval(0, 0, 0, 0, 0, 0, _RETENTION),
                error=ExportJobOutcomeCode.PROCESSING_FAILED.value,
                storage_key=None,
            )
        )
        return _affected_rows(result)


def _affected_rows(result: Any) -> int:
    return int(result.rowcount or 0)


def _has_constraint_name(error: BaseException, expected: str) -> bool:
    pending: list[object] = [error]
    visited: set[int] = set()
    while pending:
        current = pending.pop()
        key = id(current)
        if key in visited:
            continue
        visited.add(key)
        if getattr(current, "constraint_name", None) == expected:
            return True
        for attribute in ("orig", "__cause__", "__context__"):
            related = getattr(current, attribute, None)
            if isinstance(related, BaseException):
                pending.append(related)
    return False
