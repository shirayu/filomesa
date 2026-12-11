"""Tests for the parsed LiteLLM catalog cache repository."""

import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.litellm_catalog_cache_repository import LiteLLMCatalogCacheRecord
from filomesa.domain.value_objects.model_metadata import LiteLLMCapabilitySignals
from filomesa.infrastructure.database.litellm_catalog_models import LiteLLMCatalogCacheModel
from filomesa.infrastructure.database.repositories.litellm_catalog_cache import LiteLLMCatalogCacheRepositoryImpl
from filomesa.infrastructure.providers.litellm_context_catalog import DEFAULT_LITELLM_CATALOG_URL


def _row(catalog_json: str) -> LiteLLMCatalogCacheModel:
    return LiteLLMCatalogCacheModel(
        id=1,
        catalog_json=catalog_json,
        fetched_at=datetime(2026, 8, 16, tzinfo=UTC),
        fetch_url=DEFAULT_LITELLM_CATALOG_URL,
    )


def _repo_with_row(catalog_json: str) -> tuple[LiteLLMCatalogCacheRepositoryImpl, AsyncMock]:
    session = AsyncMock(spec=AsyncSession)
    result = MagicMock()
    result.scalar_one_or_none.return_value = _row(catalog_json)
    session.execute.return_value = result
    return LiteLLMCatalogCacheRepositoryImpl(session), session


@pytest.mark.asyncio
async def test_get_converts_persisted_json_to_typed_record() -> None:
    repo, _ = _repo_with_row('{"capabilities":{},"catalog":{"gpt-4o":128000}}')

    record = await repo.get()

    assert record == LiteLLMCatalogCacheRecord(
        catalog={"gpt-4o": 128000},
        fetched_at=datetime(2026, 8, 16, tzinfo=UTC),
        fetch_url=DEFAULT_LITELLM_CATALOG_URL,
    )


@pytest.mark.asyncio
async def test_get_rejects_bare_catalog_payload() -> None:
    """Rows without the current wrapper are not part of the persisted contract."""
    repo, _ = _repo_with_row('{"gpt-4o":128000}')

    with pytest.raises(ValidationError):
        await repo.get()


@pytest.mark.asyncio
async def test_get_reads_back_capability_map_from_current_row() -> None:
    repo, _ = _repo_with_row(
        '{"capabilities":{"gpt-4o":{"supports_audio_input":true,"supports_reasoning":true,"supports_vision":true}},"catalog":{"gpt-4o":128000}}'
    )

    record = await repo.get()

    assert record is not None
    assert record.capabilities == {
        "gpt-4o": LiteLLMCapabilitySignals(supports_vision=True, supports_audio_input=True, supports_reasoning=True)
    }


@pytest.mark.asyncio
async def test_get_reads_back_current_row_with_missing_capability_key_as_empty_map() -> None:
    repo, _ = _repo_with_row('{"catalog":{"gpt-4o":128000}}')

    record = await repo.get()

    assert record is not None
    assert record.catalog == {"gpt-4o": 128000}
    assert record.capabilities == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_value", [1, 0, "true", "false"])
@pytest.mark.parametrize(
    ("invalid_field", "expected"),
    [
        pytest.param(
            "supports_vision",
            LiteLLMCapabilitySignals(supports_audio_input=False, supports_audio_output=True),
            id="vision",
        ),
        pytest.param(
            "supports_audio_input",
            LiteLLMCapabilitySignals(supports_vision=True, supports_audio_output=True),
            id="audio-input",
        ),
        pytest.param(
            "supports_audio_output",
            LiteLLMCapabilitySignals(supports_vision=True, supports_audio_input=False),
            id="audio-output",
        ),
    ],
)
async def test_get_normalizes_invalid_persisted_capability_flags(
    invalid_field: str,
    invalid_value: object,
    expected: LiteLLMCapabilitySignals,
) -> None:
    capability_payload: dict[str, object] = {
        "supports_vision": True,
        "supports_audio_input": False,
        "supports_audio_output": True,
    }
    capability_payload[invalid_field] = invalid_value
    repo, _ = _repo_with_row(
        json.dumps(
            {
                "catalog": {"gpt-4o": 128000},
                "capabilities": {"gpt-4o": capability_payload},
            }
        )
    )

    record = await repo.get()

    assert record is not None
    assert record.capabilities == {"gpt-4o": expected}


@pytest.mark.asyncio
async def test_get_returns_none_when_row_absent() -> None:
    session = AsyncMock(spec=AsyncSession)
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    session.execute.return_value = result

    assert await LiteLLMCatalogCacheRepositoryImpl(session).get() is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "catalog_json",
    [
        pytest.param("not json", id="invalid-json"),
        pytest.param('["not", "a", "dict"]', id="non-dict-top-level"),
        pytest.param('{"gpt-4o":"many"}', id="legacy-row-with-non-int-tokens"),
        pytest.param('{"catalog":"not-a-dict"}', id="catalog-key-without-dict-value"),
        pytest.param('{"catalog":{"gpt-4o":"many"}}', id="current-row-with-non-int-tokens"),
    ],
)
async def test_get_raises_on_corrupt_row(catalog_json: str) -> None:
    """Corrupt rows are written only by this repository; surfacing them is the existing contract."""
    repo, _ = _repo_with_row(catalog_json)

    with pytest.raises((ValidationError, ValueError)):
        await repo.get()


@pytest.mark.asyncio
async def test_upsert_updates_existing_singleton_row() -> None:
    session = AsyncMock(spec=AsyncSession)
    row = LiteLLMCatalogCacheModel(id=1, catalog_json="{}", fetched_at=datetime(2026, 1, 1, tzinfo=UTC))
    session.get.return_value = row
    record = LiteLLMCatalogCacheRecord(
        catalog={"gpt-4o": 128000},
        fetched_at=datetime(2026, 8, 16, tzinfo=UTC),
    )

    result = await LiteLLMCatalogCacheRepositoryImpl(session).upsert(record)

    assert result == record
    assert row.catalog_json == '{"capabilities":{},"catalog":{"gpt-4o":128000}}'
    assert row.fetched_at == record.fetched_at
    assert row.fetch_url == record.fetch_url
    session.add.assert_not_called()


@pytest.mark.asyncio
async def test_upsert_writes_capability_map_without_undeclared_flags() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.get.return_value = None
    record = LiteLLMCatalogCacheRecord(
        catalog={"gpt-4o": 128000},
        capabilities={
            "gpt-4o": LiteLLMCapabilitySignals(supports_vision=True),
            "audio-model": LiteLLMCapabilitySignals(supports_audio_input=True, supports_audio_output=False),
        },
        fetched_at=datetime(2026, 8, 16, tzinfo=UTC),
    )

    result = await LiteLLMCatalogCacheRepositoryImpl(session).upsert(record)

    assert result == record
    session.add.assert_called_once()
    added_row = session.add.call_args.args[0]
    assert added_row.id == 1
    assert added_row.catalog_json == (
        '{"capabilities":{"audio-model":{"supports_audio_input":true,"supports_audio_output":false},'
        '"gpt-4o":{"supports_vision":true}},"catalog":{"gpt-4o":128000}}'
    )
    assert added_row.fetched_at == record.fetched_at
    assert added_row.fetch_url == record.fetch_url


@pytest.mark.asyncio
async def test_upsert_then_get_round_trips_capability_map() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.get.return_value = None
    record = LiteLLMCatalogCacheRecord(
        catalog={"gpt-4o": 128000},
        capabilities={
            "gpt-4o": LiteLLMCapabilitySignals(
                supports_vision=True, supports_audio_output=False, supports_reasoning=True
            )
        },
        fetched_at=datetime(2026, 8, 16, tzinfo=UTC),
        fetch_url=DEFAULT_LITELLM_CATALOG_URL,
    )

    await LiteLLMCatalogCacheRepositoryImpl(session).upsert(record)
    written_json = session.add.call_args.args[0].catalog_json

    repo, _ = _repo_with_row(written_json)
    assert await repo.get() == record
