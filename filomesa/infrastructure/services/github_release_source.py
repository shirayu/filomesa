"""Cached GitHub Releases adapter for the application's stable releases."""

import asyncio
import time

import httpx2
from pydantic import BaseModel, HttpUrl, ValidationError

from filomesa.domain.services.release_source import StableRelease
from filomesa.infrastructure.config.external_api_defaults import GITHUB_RELEASE_REQUEST_TIMEOUT_SECONDS

_LATEST_RELEASE_URL = "https://api.github.com/repos/shirayu/filomesa/releases/latest"
_SUCCESS_TTL_SECONDS = 6 * 60 * 60
_FAILURE_TTL_SECONDS = 10 * 60


class _GitHubReleaseResponse(BaseModel):
    tag_name: str
    html_url: HttpUrl
    draft: bool
    prerelease: bool


class GitHubReleaseSource:
    """Fetch and process-cache the latest official stable release per process."""

    def __init__(self, client: httpx2.AsyncClient) -> None:
        self._client = client
        self._lock = asyncio.Lock()
        self._cached_release: StableRelease | None = None
        self._cache_expires_at = 0.0
        self._cache_initialized = False

    async def get_latest_stable_release(self) -> StableRelease | None:
        if self._cache_initialized and time.monotonic() < self._cache_expires_at:
            return self._cached_release

        async with self._lock:
            if self._cache_initialized and time.monotonic() < self._cache_expires_at:
                return self._cached_release
            try:
                response = await self._client.get(
                    _LATEST_RELEASE_URL,
                    headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
                    timeout=httpx2.Timeout(GITHUB_RELEASE_REQUEST_TIMEOUT_SECONDS),
                )
                response.raise_for_status()
                release = _GitHubReleaseResponse.model_validate(response.json())
                if release.draft or release.prerelease or not _is_official_release_url(str(release.html_url)):
                    self._cached_release = None
                    self._cache_expires_at = time.monotonic() + _FAILURE_TTL_SECONDS
                else:
                    self._cached_release = StableRelease(version=release.tag_name, url=release.html_url)
                    self._cache_expires_at = time.monotonic() + _SUCCESS_TTL_SECONDS
            except httpx2.HTTPError, ValueError, ValidationError:
                self._cached_release = None
                self._cache_expires_at = time.monotonic() + _FAILURE_TTL_SECONDS
            self._cache_initialized = True
            return self._cached_release


def _is_official_release_url(value: str) -> bool:
    return value.startswith("https://github.com/shirayu/filomesa/releases/tag/")
