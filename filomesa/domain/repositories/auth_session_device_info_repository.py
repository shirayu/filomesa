"""Repository interfaces for auth session device information."""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.auth_session_device_info import AuthSessionDeviceInfo
from filomesa.domain.value_objects.identifiers import RefreshTokenFamilyId


@runtime_checkable
class AuthSessionDeviceInfoRepositoryInterface(Protocol):
    """Repository contract for recording and reading token-family device labels."""

    async def add(self, device_info: AuthSessionDeviceInfo) -> AuthSessionDeviceInfo:
        """Persist device information for one token family."""
        ...  # pragma: no cover

    async def list_by_token_family_ids(
        self, token_family_ids: list[RefreshTokenFamilyId]
    ) -> list[AuthSessionDeviceInfo]:
        """List device information for the requested token families."""
        ...  # pragma: no cover
