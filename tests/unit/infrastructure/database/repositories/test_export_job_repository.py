"""Constraint metadata traversal for export-job creation conflicts."""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from filomesa.domain.value_objects.export_job import NewExportJob
from filomesa.infrastructure.database.repositories.export_job import ExportJobRepositoryImpl, _has_constraint_name


class _DatabaseError(RuntimeError):
    def __init__(self, message: str, *, constraint_name: str | None = None, orig: BaseException | None = None) -> None:
        super().__init__(message)
        self.constraint_name = constraint_name
        self.orig = orig


def test_constraint_name_is_found_in_wrapped_database_error_chain() -> None:
    root = RuntimeError("outer")
    original = _DatabaseError("database error", constraint_name="uq_export_jobs_active_user")
    root.__cause__ = original

    assert _has_constraint_name(root, "uq_export_jobs_active_user")


def test_constraint_name_traversal_stops_on_cycles_and_ignores_other_errors() -> None:
    root = _DatabaseError("outer", orig=_DatabaseError("database error", constraint_name="other_constraint"))
    context = RuntimeError("context")
    root.__cause__ = context
    context.__context__ = root

    assert not _has_constraint_name(root, "uq_export_jobs_active_user")


@pytest.mark.asyncio
async def test_create_job_reraises_unrelated_integrity_errors() -> None:
    session = MagicMock()
    unexpected_error = IntegrityError("INSERT", {}, RuntimeError("different constraint"))
    session.flush = AsyncMock(side_effect=unexpected_error)
    job = NewExportJob(
        id=uuid4(),
        user_id=uuid4(),
        retention_seconds=86400,
        archive_size_limit_bytes=1024,
    )

    with pytest.raises(IntegrityError) as raised:
        await ExportJobRepositoryImpl(session).create_job(job)

    assert raised.value is unexpected_error
