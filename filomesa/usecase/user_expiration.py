"""Use case for recovering expired browser-check users."""

from collections.abc import Callable

from pydantic import Field

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectPrefix
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class CleanupExpiredBrowserCheckUsersUseCaseRequest(UseCaseRequest):
    """Input for one bounded cleanup batch."""

    batch_size: int = Field(gt=0)


class CleanupExpiredBrowserCheckUsersUseCaseResult(UseCaseResponse):
    """Outcome counts for one cleanup batch."""

    processed_count: int = 0
    deleted_count: int = 0
    error_count: int = 0


class CleanupExpiredBrowserCheckUsersUseCase:
    """Delete only expired reserved users after their storage prefix is removed."""

    def __init__(
        self,
        *,
        uow_factory: Callable[[], UnitOfWorkInterface],
        storage: MediaStorageInterface,
    ) -> None:
        self._uow_factory = uow_factory
        self._storage = storage

    async def execute(
        self, request: CleanupExpiredBrowserCheckUsersUseCaseRequest
    ) -> CleanupExpiredBrowserCheckUsersUseCaseResult:
        processed_count = deleted_count = error_count = 0
        while processed_count < request.batch_size:
            uow = self._uow_factory()
            async with uow:
                now = await uow.database_clock.get_now()
                users = await uow.expired_browser_check_user.list_expired_browser_check_users_for_update(
                    now=now, limit=1
                )
                if not users:
                    break
                user = users[0]
                if user.id is None:
                    error_count += 1
                    await uow.rollback()
                    break
                try:
                    await self._storage.delete_prefix(_user_storage_prefix(user.id))
                    if not await uow.expired_browser_check_user.delete_user(user.id):
                        raise AppException(
                            DatabaseErrorCode.QUERY_ERROR,
                            "expired browser-check user disappeared before deletion",
                        )
                    await uow.commit()
                except Exception:
                    await uow.rollback()
                    error_count += 1
                    break
            processed_count += 1
            deleted_count += 1
        return CleanupExpiredBrowserCheckUsersUseCaseResult(
            processed_count=processed_count,
            deleted_count=deleted_count,
            error_count=error_count,
        )


def _user_storage_prefix(user_id: UserId) -> MediaObjectPrefix:
    """Build the user-owned storage prefix from the domain key contract."""
    from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder

    return MediaKeyBuilder.user_prefix(user_id=user_id)
