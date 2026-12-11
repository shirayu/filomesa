"""Tests for the GitHub stable release adapter."""

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx2
import pytest

from filomesa.infrastructure.services.github_release_source import GitHubReleaseSource


class _FixtureTransport(httpx2.AsyncBaseTransport):
    def __init__(self, payload: dict[str, Any] | None = None, *, timeout: bool = False) -> None:
        self.payload = payload
        self.timeout = timeout
        self.calls = 0
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.block = False

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        self.calls += 1
        if self.block:
            self.started.set()
            await self.release.wait()
        if self.timeout:
            raise httpx2.ReadTimeout("release lookup timed out", request=request)
        return httpx2.Response(200, json=self.payload)


def _fixture(name: str) -> dict[str, Any]:
    return json.loads(Path(f"tests/fixtures/release_updates/{name}").read_text())


@pytest.mark.asyncio
async def test_latest_stable_release_is_cached_for_process() -> None:
    transport = _FixtureTransport(_fixture("latest-stable.json"))
    async with httpx2.AsyncClient(transport=transport) as client:
        source = GitHubReleaseSource(client)

        first = await source.get_latest_stable_release()
        second = await source.get_latest_stable_release()

    assert first is not None
    assert first.version == "2026.10.23.2"
    assert str(first.url) == "https://github.com/shirayu/filomesa/releases/tag/2026.10.23.2"
    assert second == first
    assert transport.calls == 1


@pytest.mark.asyncio
async def test_concurrent_cache_miss_only_fetches_release_once() -> None:
    transport = _FixtureTransport(_fixture("latest-stable.json"))
    transport.block = True
    async with httpx2.AsyncClient(transport=transport) as client:
        source = GitHubReleaseSource(client)
        first = asyncio.create_task(source.get_latest_stable_release())
        await transport.started.wait()
        second = asyncio.create_task(source.get_latest_stable_release())
        await asyncio.sleep(0)
        transport.release.set()

        first_release, second_release = await asyncio.gather(first, second)

    assert first_release is not None
    assert second_release == first_release
    assert transport.calls == 1


@pytest.mark.asyncio
async def test_prerelease_payload_is_unavailable() -> None:
    transport = _FixtureTransport(_fixture("prerelease.json"))
    async with httpx2.AsyncClient(transport=transport) as client:
        source = GitHubReleaseSource(client)

        assert await source.get_latest_stable_release() is None
    assert transport.calls == 1


@pytest.mark.asyncio
async def test_timeout_is_cached_as_unavailable() -> None:
    transport = _FixtureTransport(timeout=True)
    async with httpx2.AsyncClient(transport=transport) as client:
        source = GitHubReleaseSource(client)

        assert await source.get_latest_stable_release() is None
        assert await source.get_latest_stable_release() is None
    assert transport.calls == 1
