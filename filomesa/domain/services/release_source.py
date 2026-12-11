"""Read-only source contract for stable application releases."""

from typing import Protocol

from pydantic import BaseModel, HttpUrl


class StableRelease(BaseModel):
    """A published stable release and its official reference URL."""

    version: str
    url: HttpUrl


class ReleaseSource(Protocol):
    """Provides the newest published stable application release."""

    async def get_latest_stable_release(
        self,
    ) -> (
        StableRelease | None
    ): ...  # pragma: no cover  # lint: uow-exempt - external read-only release metadata is not persistence
