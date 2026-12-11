"""SQLAlchemy admin media scan run repository."""

from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime
from typing import Any, cast

from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.repositories.admin_media_scan_run_repository import (
    AdminMediaScanRunCreate,
    AdminMediaScanRunListFilters,
    AdminMediaScanRunListPage,
    AdminMediaScanRunRecord,
    AdminMediaScanRunRepositoryInterface,
    AdminMediaScanRunUpdate,
)
from filomesa.domain.value_objects.identifiers import ScanRunId
from filomesa.infrastructure.database.admin_media_models import AdminMediaScanRunModel


class AdminMediaScanRunRepositoryImpl(AdminMediaScanRunRepositoryInterface):
    """SQLAlchemy implementation for aggregate-only scan run history."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_scan_run(self, data: AdminMediaScanRunCreate) -> AdminMediaScanRunRecord:
        row = AdminMediaScanRunModel(
            id=data.scan_run_id,
            actor_user_id=data.actor_user_id,
            status=data.status,
            criteria=data.criteria,
            started_at=data.started_at,
            created_at=data.created_at,
        )
        self._session.add(row)
        await self._session.flush()
        return _record_from_model(row)

    async def update_scan_run(
        self,
        scan_run_id: ScanRunId,
        data: AdminMediaScanRunUpdate,
    ) -> AdminMediaScanRunRecord | None:
        row = await self._session.get(AdminMediaScanRunModel, scan_run_id)
        if row is None:
            return None
        row.status = data.status
        row.summary = data.summary
        row.completed_at = data.completed_at
        row.error_message = data.error_message
        self._session.add(row)
        await self._session.flush()
        return _record_from_model(row)

    async def get_scan_run(self, scan_run_id: ScanRunId) -> AdminMediaScanRunRecord | None:
        row = await self._session.get(AdminMediaScanRunModel, scan_run_id)
        return _record_from_model(row) if row is not None else None

    async def list_scan_runs(self, filters: AdminMediaScanRunListFilters) -> AdminMediaScanRunListPage:
        statement = select(AdminMediaScanRunModel).order_by(
            desc(cast(Any, AdminMediaScanRunModel.created_at)),
            desc(cast(Any, AdminMediaScanRunModel.id)),
        )
        cursor = _decode_cursor(filters.cursor)
        if cursor is not None:
            created_at, scan_run_id = cursor
            statement = statement.where(
                (AdminMediaScanRunModel.created_at < created_at)
                | (
                    (AdminMediaScanRunModel.created_at == created_at)
                    & (cast(Any, AdminMediaScanRunModel.id) < scan_run_id)
                )
            )
        result = await self._session.execute(statement.limit(filters.limit + 1))
        rows = list(result.scalars().all())
        page_rows = rows[: filters.limit]
        next_cursor = _encode_cursor(page_rows[-1]) if len(rows) > filters.limit and page_rows else None
        return AdminMediaScanRunListPage(
            items=tuple(_record_from_model(row) for row in page_rows),
            next_cursor=next_cursor,
        )


def _record_from_model(row: AdminMediaScanRunModel) -> AdminMediaScanRunRecord:
    return AdminMediaScanRunRecord(
        scan_run_id=row.id,
        actor_user_id=row.actor_user_id,
        status=row.status,
        criteria=dict(row.criteria),
        summary=dict(row.summary) if row.summary is not None else None,
        started_at=row.started_at,
        completed_at=row.completed_at,
        error_message=row.error_message,
        created_at=row.created_at,
    )


def _encode_cursor(row: AdminMediaScanRunModel) -> str:
    payload = {"created_at": row.created_at.isoformat(), "id": str(row.id)}
    return base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")


def _decode_cursor(cursor: str | None) -> tuple[datetime, uuid.UUID] | None:
    if cursor is None:
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
        return datetime.fromisoformat(payload["created_at"]), uuid.UUID(payload["id"])
    except KeyError, TypeError, ValueError, json.JSONDecodeError:
        return None
