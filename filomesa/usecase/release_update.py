"""Compare the installed application version with the latest stable release."""

from pydantic import BaseModel, HttpUrl

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.release_source import ReleaseSource
from filomesa.domain.value_objects.app_release_version import AppReleaseVersion
from filomesa.domain.value_objects.release_update import ReleaseUpdateStatus


class ReleaseUpdateResult(BaseModel):
    """Administrator-facing result of a stable release check."""

    status: ReleaseUpdateStatus
    current_version: str
    latest_stable_version: str | None = None
    release_url: HttpUrl | None = None


class CheckReleaseUpdateUseCase:
    """Check a stable release source without affecting application availability."""

    def __init__(self, release_source: ReleaseSource) -> None:
        self._release_source = release_source

    async def execute(self, current_version: str) -> ReleaseUpdateResult:
        try:
            current_release = AppReleaseVersion.parse(current_version)
        except AppException:
            return ReleaseUpdateResult(status=ReleaseUpdateStatus.UNAVAILABLE, current_version=current_version)

        try:
            release = await self._release_source.get_latest_stable_release()
        except Exception:
            return ReleaseUpdateResult(status=ReleaseUpdateStatus.UNAVAILABLE, current_version=current_version)

        if release is None:
            return ReleaseUpdateResult(status=ReleaseUpdateStatus.UNAVAILABLE, current_version=current_version)

        try:
            release_version = AppReleaseVersion.parse(release.version)
        except AppException:
            return ReleaseUpdateResult(status=ReleaseUpdateStatus.UNAVAILABLE, current_version=current_version)

        if release_version <= current_release:
            return ReleaseUpdateResult(status=ReleaseUpdateStatus.UP_TO_DATE, current_version=current_version)

        return ReleaseUpdateResult(
            status=ReleaseUpdateStatus.UPDATE_AVAILABLE,
            current_version=current_version,
            latest_stable_version=str(release_version),
            release_url=release.url,
        )
