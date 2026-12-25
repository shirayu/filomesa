"""Tests for SystemConfigRepositoryImpl."""

import json
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.system_config import CorsSettings, LLMProviderSettings
from filomesa.domain.value_objects.system_config import (
    SystemConfig as SystemConfigEntity,
)
from filomesa.infrastructure.database.models import SystemConfig
from filomesa.infrastructure.repositories.system_config_repository_impl import (
    SystemConfigRepositoryImpl,
)


class TestSystemConfigRepositoryImpl:
    """Test cases for SystemConfigRepositoryImpl."""

    @pytest.fixture
    def mock_session(self) -> AsyncMock:
        """Mock database session."""
        return AsyncMock(spec=AsyncSession)

    @pytest.fixture
    def repository(self, mock_session: AsyncMock) -> SystemConfigRepositoryImpl:
        """SystemConfigRepositoryImpl instance with mocked session."""
        return SystemConfigRepositoryImpl(mock_session)

    @pytest.fixture
    def sample_config_entity(self) -> SystemConfigEntity:
        """Sample system configuration entity for testing."""
        return SystemConfigEntity(
            cors=CorsSettings(origins=["http://localhost:3000"], credentials=True),
        )

    @pytest.fixture
    def sample_config_model(self, sample_config_entity: SystemConfigEntity) -> SystemConfig:
        """Sample system configuration model for testing."""
        return SystemConfig(
            id=1,
            config_json=sample_config_entity.model_dump_json(),
        )

    class TestGet:
        """Test cases for get method."""

        @pytest.mark.asyncio
        async def test_get_json_without_maintenance_uses_maintenance_defaults(
            self,
            repository: SystemConfigRepositoryImpl,
            mock_session: AsyncMock,
        ) -> None:
            """A persisted config from before maintenance ownership uses new defaults."""
            mock_result = Mock()
            mock_result.scalar_one_or_none = Mock(
                return_value=SystemConfig(
                    id=1,
                    config_json=(
                        '{"cors":{"origins":["http://localhost:3000"],"credentials":true},'
                        '"export":{"zip_max_sessions":30,"zip_max_media_total_bytes":524288000,'
                        '"zip_import_max_archive_bytes":104857600,"zip_import_max_uncompressed_bytes":524288000,'
                        '"zip_import_max_members":1000,"export_job_retention_seconds":86400,'
                        '"export_job_max_archive_bytes":2147483648}}'
                    ),
                )
            )
            mock_session.execute = AsyncMock(return_value=mock_result)

            result = await repository.get()

            assert result is not None
            assert result.chat_streaming.abort_persist_timeout_seconds == 5
            assert result.maintenance.model_dump(mode="json") == {
                "cleanup_old_sessions": {"batch_limit": 100, "retention_days": None},
                "cleanup_expired_pending_media": {
                    "pending_retention_seconds": 86_400,
                    "page_limit": 100,
                    "expired_pending_warning_threshold": 10,
                },
                "scan_media_integrity": {"scan_max_pages": None, "page_limit": 100},
                "cleanup_orphaned_media": {
                    "candidate_page_limit": 100,
                    "claim_batch_limit": 200,
                    "claim_retry_seconds": 900,
                    "orphaned_warning_threshold": 10,
                },
                "cleanup_expired_temporary_assets": {"batch_size": 200},
                "cleanup_expired_browser_check_users": {"batch_size": 100},
                "cleanup_expired_runtime_records": {
                    "batch_limit": 500,
                    "device_info_retention_days": None,
                    "model_lease_retention_days": None,
                    "auth_session_retention_days": None,
                },
            }

        def test_discards_legacy_attachment_limits_and_uses_message_default(self) -> None:
            payload = SystemConfigEntity().model_dump(mode="json")
            payload["media"].pop("message_text_max_bytes")
            payload["media"]["text_attachment_max_count"] = 17
            payload["media"]["text_attachment_max_bytes"] = 90_000
            payload["media"]["text_attachment_total_max_bytes"] = 250_000

            result = SystemConfigRepositoryImpl._validate_persisted_config(json.dumps(payload))

            assert result.media.message_text_max_bytes == 1_048_576
            assert "text_attachment_max_count" not in result.media.model_dump()

        def test_discards_legacy_attachment_count_and_preserves_configured_message_limit(self) -> None:
            payload = SystemConfigEntity().model_dump(mode="json")
            payload["media"]["text_attachment_max_count"] = 17
            payload["media"]["message_text_max_bytes"] = 90_000

            result = SystemConfigRepositoryImpl._validate_persisted_config(json.dumps(payload))

            assert result.media.message_text_max_bytes == 90_000
            assert "text_attachment_max_count" not in result.media.model_dump()

        @pytest.mark.asyncio
        async def test_get_success(
            self,
            repository: SystemConfigRepositoryImpl,
            mock_session: AsyncMock,
            sample_config_model: SystemConfig,
        ) -> None:
            """Test successful configuration retrieval."""
            mock_result = Mock()
            mock_result.scalar_one_or_none = Mock(return_value=sample_config_model)
            mock_session.execute = AsyncMock(return_value=mock_result)

            result = await repository.get()

            assert result is not None
            assert result.cors.origins == ["http://localhost:3000"]
            mock_session.execute.assert_called_once()

        @pytest.mark.asyncio
        async def test_get_not_found(self, repository: SystemConfigRepositoryImpl, mock_session: AsyncMock) -> None:
            """Test configuration retrieval when not found."""
            mock_result = Mock()
            mock_result.scalar_one_or_none = Mock(return_value=None)
            mock_session.execute = AsyncMock(return_value=mock_result)

            result = await repository.get()

            assert result is None
            mock_session.execute.assert_called_once()

        @pytest.mark.asyncio
        @pytest.mark.parametrize(
            "config_json",
            [
                '{"logging":{"level":"DEBUG","format":"json"}}',
                '{"export": null}',
                '{"export": {"zip_max_sessions": 0}}',
            ],
        )
        async def test_get_rejects_invalid_persisted_export_without_repair(
            self,
            config_json: str,
            repository: SystemConfigRepositoryImpl,
            mock_session: AsyncMock,
        ) -> None:
            db_config = SystemConfig(id=1, config_json=config_json)
            mock_result = Mock()
            mock_result.scalar_one_or_none = Mock(return_value=db_config)
            mock_session.execute = AsyncMock(return_value=mock_result)

            with pytest.raises(ValidationError):
                await repository.get()

            assert db_config.config_json == config_json
            mock_session.flush.assert_not_awaited()

    class TestUpsert:
        """Test cases for upsert method."""

        @pytest.mark.asyncio
        async def test_upsert_persists_unmasked_secrets(
            self,
            repository: SystemConfigRepositoryImpl,
            mock_session: AsyncMock,
        ) -> None:
            """Ensure SecretStr values are serialized without masking."""
            mock_result = Mock()
            mock_result.scalar_one_or_none = Mock(return_value=None)
            mock_session.execute = AsyncMock(return_value=mock_result)
            mock_session.add = Mock()

            sample_config_entity = SystemConfigEntity(
                cors=CorsSettings(origins=["http://localhost:3000"], credentials=True),
                llm_provider=LLMProviderSettings(api_key=SecretStr("provider-secret")),
            )

            await repository.upsert(sample_config_entity)

            assert mock_session.add.called
            added_config = mock_session.add.call_args[0][0]
            assert "**********" not in added_config.config_json
            assert "provider-secret" in added_config.config_json

        @pytest.mark.asyncio
        async def test_upsert_create_new(
            self,
            repository: SystemConfigRepositoryImpl,
            mock_session: AsyncMock,
            sample_config_entity: SystemConfigEntity,
        ) -> None:
            """Test creating a new configuration."""
            mock_result = Mock()
            mock_result.scalar_one_or_none = Mock(return_value=None)
            mock_session.execute = AsyncMock(return_value=mock_result)
            mock_session.add = Mock()

            result = await repository.upsert(sample_config_entity)

            mock_session.add.assert_called_once()
            assert result.cors.origins == ["http://localhost:3000"]

        @pytest.mark.asyncio
        async def test_upsert_update_existing(
            self,
            repository: SystemConfigRepositoryImpl,
            mock_session: AsyncMock,
            sample_config_model: SystemConfig,
            sample_config_entity: SystemConfigEntity,
        ) -> None:
            """Test updating an existing configuration."""
            mock_result = Mock()
            mock_result.scalar_one_or_none = Mock(return_value=sample_config_model)
            mock_session.execute = AsyncMock(return_value=mock_result)
            mock_session.commit = AsyncMock()
            mock_session.refresh = AsyncMock()
            mock_session.add = Mock()

            updated_entity = sample_config_entity.model_copy(
                update={"cors": CorsSettings(origins=["https://example.com"], credentials=True)}
            )

            result = await repository.upsert(updated_entity)

            assert result.cors.origins == ["https://example.com"]
            mock_session.add.assert_not_called()
