"""Tests for stable release comparison behavior."""

import json
from pathlib import Path

import pytest
from pydantic import HttpUrl

from filomesa.domain.services.release_source import StableRelease
from filomesa.domain.value_objects.release_update import ReleaseUpdateStatus
from filomesa.usecase.release_update import CheckReleaseUpdateUseCase


class _FixedReleaseSource:
    def __init__(self, release: StableRelease | None) -> None:
        self.release = release

    async def get_latest_stable_release(self) -> StableRelease | None:
        return self.release


class _FailingReleaseSource:
    async def get_latest_stable_release(self) -> StableRelease | None:
        raise OSError("release metadata is unavailable")


def _release_fixture() -> StableRelease:
    payload = json.loads(Path("tests/fixtures/release_updates/latest-stable.json").read_text())
    return StableRelease(version=payload["tag_name"], url=payload["html_url"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("current_version", "expected_status", "expected_candidate"),
    [
        ("2026.10.23.1", ReleaseUpdateStatus.UPDATE_AVAILABLE, "2026.10.23.2"),
        ("2026.10.23.2", ReleaseUpdateStatus.UP_TO_DATE, None),
        ("2026.10.24.1", ReleaseUpdateStatus.UP_TO_DATE, None),
    ],
)
async def test_release_comparison_uses_numeric_stable_versions(
    current_version: str,
    expected_status: ReleaseUpdateStatus,
    expected_candidate: str | None,
) -> None:
    result = await CheckReleaseUpdateUseCase(_FixedReleaseSource(_release_fixture())).execute(current_version)

    assert result.status is expected_status
    assert result.latest_stable_version == expected_candidate
    assert (str(result.release_url) if result.release_url else None) == (
        "https://github.com/shirayu/filomesa/releases/tag/2026.10.23.2" if expected_candidate else None
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("current_version", ["unknown", "1.2", "1.2.3", "v2026.10.23.1"])
async def test_unparsable_current_version_is_unknown_not_latest(current_version: str) -> None:
    result = await CheckReleaseUpdateUseCase(_FixedReleaseSource(_release_fixture())).execute(current_version)

    assert result.status is ReleaseUpdateStatus.UNAVAILABLE
    assert result.latest_stable_version is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "current_version",
    ["2026.02.3.1", "2026.2.03.1", "2026.2.29.1", "2026.10.23.0"],
)
async def test_leading_zero_version_is_unavailable(current_version: str) -> None:
    result = await CheckReleaseUpdateUseCase(_FixedReleaseSource(_release_fixture())).execute(current_version)

    assert result.status is ReleaseUpdateStatus.UNAVAILABLE
    assert result.current_version == current_version


@pytest.mark.asyncio
async def test_release_source_failure_is_unavailable() -> None:
    result = await CheckReleaseUpdateUseCase(_FailingReleaseSource()).execute("2026.10.23.1")

    assert result.status is ReleaseUpdateStatus.UNAVAILABLE
    assert result.current_version == "2026.10.23.1"
    assert result.latest_stable_version is None


@pytest.mark.asyncio
async def test_unparsable_latest_version_is_unavailable() -> None:
    release = StableRelease(
        version="v2026.10.23.3",
        url=HttpUrl("https://github.com/shirayu/filomesa/releases/tag/v2026.10.23.3"),
    )

    result = await CheckReleaseUpdateUseCase(_FixedReleaseSource(release)).execute("2026.10.23.1")

    assert result.status is ReleaseUpdateStatus.UNAVAILABLE
    assert result.latest_stable_version is None


@pytest.mark.asyncio
async def test_latest_version_with_oversized_sequence_is_unavailable() -> None:
    release = StableRelease(
        version=f"2026.10.23.{'1' * 4301}",
        url=HttpUrl("https://github.com/shirayu/filomesa/releases/tag/invalid"),
    )

    result = await CheckReleaseUpdateUseCase(_FixedReleaseSource(release)).execute("2026.10.23.1")

    assert result.status is ReleaseUpdateStatus.UNAVAILABLE
    assert result.current_version == "2026.10.23.1"
    assert result.latest_stable_version is None


@pytest.mark.asyncio
async def test_missing_release_is_unavailable_not_latest() -> None:
    result = await CheckReleaseUpdateUseCase(_FixedReleaseSource(None)).execute("2026.10.23.1")

    assert result.status is ReleaseUpdateStatus.UNAVAILABLE
    assert result.latest_stable_version is None
