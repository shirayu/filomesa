"""Create and dispatch a durable whole-account export job."""

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.export_job import ExportJobOutcomeCode, ExportJobRecord, NewExportJob
from filomesa.domain.value_objects.identifiers import ExportJobId, UserId


class CreateExportJobUseCase:
    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, *, user_id: UserId, job_id: ExportJobId) -> ExportJobRecord:
        async with self._uow:
            config = await self._uow.system_config.get()
            if config is None:
                from filomesa.domain.value_objects.system_config import SystemConfig

                config = SystemConfig()
            export_settings = config.export
            created = await self._uow.export_job_creator.create_job(
                NewExportJob(
                    id=job_id,
                    user_id=user_id,
                    retention_seconds=export_settings.export_job_retention_seconds,
                    archive_size_limit_bytes=export_settings.export_job_max_archive_bytes,
                )
            )
            await self._uow.commit()
        return created

    async def fail_dispatch(self, job_id: ExportJobId) -> None:
        async with self._uow:
            await self._uow.export_job_creator.fail_pending_job(
                job_id,
                ExportJobOutcomeCode.PROCESSING_FAILED,
            )
            await self._uow.commit()
