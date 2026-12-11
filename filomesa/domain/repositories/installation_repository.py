"""Installation lifecycle repository contract."""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.installation import InstallationState, InstallationStatus


@runtime_checkable
class InstallationRepositoryInterface(Protocol):
    """Read the singleton installation row and conditionally complete it."""

    async def get(self) -> InstallationState | None:
        """Return the singleton state, or None when it is missing."""
        ...  # pragma: no cover

    async def complete(self, *, expected_status: InstallationStatus) -> bool:
        """Complete only when the persisted state still has the expected status."""
        ...  # pragma: no cover


__all__ = ["InstallationRepositoryInterface"]
