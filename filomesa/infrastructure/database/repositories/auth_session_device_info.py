"""Auth session device information repository implementation."""

from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import delete, exists
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import select

from filomesa.domain.repositories.auth_session_device_info_repository import (
    AuthSessionDeviceInfoRepositoryInterface,
)
from filomesa.domain.value_objects.auth_session_device_info import AuthSessionDeviceInfo as DomainAuthSessionDeviceInfo
from filomesa.domain.value_objects.identifiers import RefreshTokenFamilyId
from filomesa.infrastructure.database.models import AuthSession as AuthSessionModel
from filomesa.infrastructure.database.models import AuthSessionDeviceInfo as AuthSessionDeviceInfoModel
from filomesa.infrastructure.database.models import RefreshSession as RefreshSessionModel


class AuthSessionDeviceInfoRepository(AuthSessionDeviceInfoRepositoryInterface):
    """Repository for token-family-scoped device labels."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def add(self, device_info: DomainAuthSessionDeviceInfo) -> DomainAuthSessionDeviceInfo:
        """Persist device information for a newly-created token family."""
        model = AuthSessionDeviceInfoModel(
            token_family_id=device_info.token_family_id,
            device_label=device_info.device_label,
            created_at=device_info.created_at or datetime.now(UTC),
        )
        self.db.add(model)
        await self.db.flush()
        await self.db.refresh(model)
        return self._convert_to_domain_entity(model)

    async def list_by_token_family_ids(
        self, token_family_ids: list[RefreshTokenFamilyId]
    ) -> list[DomainAuthSessionDeviceInfo]:
        """Load labels for a batch of token families."""
        if not token_family_ids:
            return []
        family_filter = cast(
            "ColumnElement[bool]", cast(Any, AuthSessionDeviceInfoModel.token_family_id).in_(token_family_ids)
        )
        result = await self.db.execute(select(AuthSessionDeviceInfoModel).where(family_filter))
        return [self._convert_to_domain_entity(model) for model in result.scalars().all()]

    async def delete_orphaned(self, *, created_before: datetime, limit: int) -> int:
        """Delete up to ``limit`` old rows whose token family has no session, returning the count."""
        info_family = cast(Any, AuthSessionDeviceInfoModel.token_family_id)
        has_refresh_session = exists().where(cast(Any, RefreshSessionModel.token_family_id) == info_family)
        has_auth_session = exists().where(cast(Any, AuthSessionModel.token_family_id) == info_family)
        candidates = (
            select(AuthSessionDeviceInfoModel.token_family_id)
            .where(
                cast("ColumnElement[bool]", AuthSessionDeviceInfoModel.created_at < created_before),
                ~has_refresh_session,
                ~has_auth_session,
            )
            .order_by(cast(Any, AuthSessionDeviceInfoModel.created_at))
            .limit(limit)
        )
        result = await self.db.execute(
            delete(AuthSessionDeviceInfoModel)
            .where(info_family.in_(candidates))
            .execution_options(synchronize_session=False)
        )
        return cast("int", cast(Any, result).rowcount)

    @staticmethod
    def _convert_to_domain_entity(model: AuthSessionDeviceInfoModel) -> DomainAuthSessionDeviceInfo:
        """Convert an infrastructure model to a domain entity."""
        return DomainAuthSessionDeviceInfo(
            token_family_id=model.token_family_id,
            device_label=model.device_label,
            created_at=model.created_at,
        )
