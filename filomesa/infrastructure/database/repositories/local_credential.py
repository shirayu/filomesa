"""SQLAlchemy repository for local password credentials."""

from datetime import datetime
from typing import cast

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import select

from filomesa.domain.entities.user import User as DomainUser
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.local_credential_repository import LocalCredentialRepositoryInterface
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.infrastructure.database.models import LocalCredential as LocalCredentialModel
from filomesa.infrastructure.database.models import User as UserModel
from filomesa.infrastructure.database.repositories.user import UserRepository


class LocalCredentialRepository(LocalCredentialRepositoryInterface):
    """Own password hashes and password mutation timestamps."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_user_with_password_hash(self, username: str) -> tuple[DomainUser, str] | None:
        result = await self._session.execute(
            select(UserModel, LocalCredentialModel.password_hash)
            .join(
                LocalCredentialModel,
                cast(ColumnElement[bool], LocalCredentialModel.user_id == UserModel.id),
            )
            .where(UserModel.username == username)
        )
        row = result.first()
        if row is None:
            return None
        user = UserRepository(self._session).convert_to_domain_user(row[0])
        return user, row[1]

    async def get_password_hash_for_update(self, user_id: UserId) -> str | None:
        result = await self._session.execute(
            select(LocalCredentialModel).where(LocalCredentialModel.user_id == user_id).with_for_update()
        )
        credential = result.scalar_one_or_none()
        return credential.password_hash if credential is not None else None

    async def create(self, user_id: UserId, password_hash: str, changed_at: datetime | None = None) -> None:
        self._session.add(
            LocalCredentialModel(user_id=user_id, password_hash=password_hash, password_changed_at=changed_at)
        )
        await self._session.flush()

    async def replace_password(self, user_id: UserId, password_hash: str, changed_at: datetime) -> None:
        result = await self._session.execute(
            select(LocalCredentialModel).where(LocalCredentialModel.user_id == user_id).with_for_update()
        )
        credential = result.scalar_one_or_none()
        if credential is None:
            raise AppException(AuthErrorCode.USER_NOT_FOUND)
        credential.password_hash = password_hash
        credential.password_changed_at = changed_at
        await self._session.flush()
