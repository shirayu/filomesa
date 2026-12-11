"""Tests for ProviderConfigDomainService."""

from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.services.provider_config_domain_service import ProviderConfigDomainService
from tests.unit.stubs.provider_config_repositories import (
    StubProviderConfigCommandRepository,
    StubProviderConfigQueryRepository,
)


class TrackingProviderConfigQueryRepository(StubProviderConfigQueryRepository):
    """Stub query repository with configurable API key return."""

    def __init__(self, api_key: str | None = None) -> None:
        super().__init__()
        self._api_key = api_key

    async def get_api_key(self, provider_id: str) -> str | None:
        return self._api_key


@pytest.fixture
def provider_config() -> ProviderConfig:
    """Sample provider config for tests."""
    return ProviderConfig(
        id="provider-1",
        name="Test Provider",
        provider_type="openai_compatible",
        base_url="https://example.com",
        timeout_seconds=30,
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


@pytest.mark.asyncio
async def test_get_api_key_returns_value(provider_config: ProviderConfig) -> None:
    """get_api_key should return the stored API key."""
    query_repo = TrackingProviderConfigQueryRepository(api_key="secret-key")
    command_repo = StubProviderConfigCommandRepository(query_repo)
    query_repo._store(provider_config)

    service = ProviderConfigDomainService(query_repo, command_repo)

    result = await service.get_api_key(provider_config.id)

    assert result == "secret-key"
