"""Tests for the dedicated title generation model enabled flag and model ID."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_title_generation import ChatTitleGenerationSettings
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_settings_groups import ChatSettingsGroup
from filomesa.usecase.user_setting_update import UpdateUserSettingUseCase, UpdateUserSettingUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestUpdateTitleGenerationModelSetting:
    """Tests for the dedicated title generation model enabled flag and model ID."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Create stub unit of work."""
        return StubUnitOfWork()

    @pytest.fixture
    def use_case(self, uow: StubUnitOfWork) -> UpdateUserSettingUseCase:
        """Create UpdateUserSettingUseCase instance."""
        return UpdateUserSettingUseCase(
            unit_of_work=uow,
            media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
            pending_retention_seconds=24 * 3600,
        )

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.UUID("00000000-0000-0000-0000-000000000002")

    @pytest.mark.asyncio
    async def test_disabled_with_no_model_id_is_default(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        result = await use_case.execute(UpdateUserSettingUseCaseRequest(user_id=user_id))

        assert result.setting.chat.title_generation.title_generation_model_enabled is False
        assert result.setting.chat.title_generation.title_generation_model_id is None

    @pytest.mark.asyncio
    async def test_update_without_title_generation_keeps_saved_context_limit(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            chat=ChatSettingsGroup(
                title_generation=ChatTitleGenerationSettings(title_generation_context_max_chars=4500)
            ),
        )

        result = await use_case.execute(UpdateUserSettingUseCaseRequest(user_id=user_id))

        assert result.setting.chat.title_generation.title_generation_context_max_chars == 4500

    @pytest.mark.asyncio
    async def test_legacy_title_generation_update_keeps_saved_context_limit(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            chat=ChatSettingsGroup(
                title_generation=ChatTitleGenerationSettings(title_generation_context_max_chars=4500)
            ),
        )

        legacy_request = UpdateUserSettingUseCaseRequest.model_validate(
            {
                "user_id": user_id,
                "title_generation": {"auto_title_generation_enabled": False},
            }
        )
        result = await use_case.execute(legacy_request)

        assert result.setting.chat.title_generation.auto_title_generation_enabled is False
        assert result.setting.chat.title_generation.title_generation_context_max_chars == 4500

    @pytest.mark.asyncio
    async def test_disabled_with_model_id_keeps_id(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        result = await use_case.execute(
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                title_generation=ChatTitleGenerationSettings(
                    title_generation_model_enabled=False,
                    title_generation_model_id="model-a",
                ),
            )
        )

        assert result.setting.chat.title_generation.title_generation_model_enabled is False
        assert result.setting.chat.title_generation.title_generation_model_id == "primary/model-a"

    @pytest.mark.asyncio
    async def test_enabled_with_model_id_round_trips(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        result = await use_case.execute(
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                title_generation=ChatTitleGenerationSettings(
                    title_generation_model_enabled=True,
                    title_generation_model_id="model-a",
                ),
            )
        )

        assert result.setting.chat.title_generation.title_generation_model_enabled is True
        assert result.setting.chat.title_generation.title_generation_model_id == "primary/model-a"

    @pytest.mark.asyncio
    async def test_enabling_without_id_when_no_id_was_ever_saved_is_rejected(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(
                UpdateUserSettingUseCaseRequest(
                    user_id=user_id,
                    title_generation=ChatTitleGenerationSettings(title_generation_model_enabled=True),
                )
            )

        assert exc_info.value.error_code is ValidationErrorCode.FIELD_REQUIRED

    @pytest.mark.asyncio
    async def test_enabling_replaces_saved_model_id_when_whole_submodel_is_sent(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            chat=ChatSettingsGroup(
                title_generation=ChatTitleGenerationSettings(
                    title_generation_model_enabled=False, title_generation_model_id="model-a"
                )
            ),
        )

        result = await use_case.execute(
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                title_generation=ChatTitleGenerationSettings(
                    title_generation_model_enabled=True, title_generation_model_id="model-a"
                ),
            )
        )

        assert result.setting.chat.title_generation.title_generation_model_enabled is True
        assert result.setting.chat.title_generation.title_generation_model_id == "primary/model-a"

    @pytest.mark.asyncio
    async def test_enabling_with_explicit_null_id_is_rejected(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            chat=ChatSettingsGroup(
                title_generation=ChatTitleGenerationSettings(
                    title_generation_model_enabled=False, title_generation_model_id="model-a"
                )
            ),
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(
                UpdateUserSettingUseCaseRequest(
                    user_id=user_id,
                    title_generation=ChatTitleGenerationSettings(
                        title_generation_model_enabled=True,
                        title_generation_model_id=None,
                    ),
                )
            )

        assert exc_info.value.error_code is ValidationErrorCode.FIELD_REQUIRED

    @pytest.mark.asyncio
    async def test_rejected_update_does_not_change_stored_setting(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        with pytest.raises(AppException):
            await use_case.execute(
                UpdateUserSettingUseCaseRequest(
                    user_id=user_id,
                    title_generation=ChatTitleGenerationSettings(title_generation_model_enabled=True),
                )
            )

        stored = await uow._user_setting_query.get_by_user_id(user_id)
        assert stored is None

    @pytest.mark.asyncio
    async def test_explicit_null_clears_saved_model_id_while_disabled(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            chat=ChatSettingsGroup(
                title_generation=ChatTitleGenerationSettings(
                    title_generation_model_enabled=False, title_generation_model_id="model-a"
                )
            ),
        )

        result = await use_case.execute(
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                title_generation=ChatTitleGenerationSettings(title_generation_model_id=None),
            )
        )

        assert result.setting.chat.title_generation.title_generation_model_enabled is False
        assert result.setting.chat.title_generation.title_generation_model_id is None

    @pytest.mark.asyncio
    async def test_omitted_fields_preserve_existing_enabled_state(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            chat=ChatSettingsGroup(
                title_generation=ChatTitleGenerationSettings(
                    title_generation_model_enabled=True, title_generation_model_id="model-a"
                )
            ),
        )

        result = await use_case.execute(UpdateUserSettingUseCaseRequest(user_id=user_id))

        assert result.setting.chat.title_generation.title_generation_model_enabled is True
        assert result.setting.chat.title_generation.title_generation_model_id == "model-a"

    @pytest.mark.asyncio
    async def test_model_id_is_qualified_through_provider_registry(
        self,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        registry = MagicMock(spec=ProviderRegistryInterface)
        registry.resolve_identifier_async = AsyncMock(
            spec=ProviderRegistryInterface.resolve_identifier_async,
            return_value=ModelIdentifier.parse("provider-a/model-a"),
        )
        use_case = UpdateUserSettingUseCase(
            unit_of_work=uow,
            media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
            pending_retention_seconds=24 * 3600,
            provider_registry=registry,
        )

        result = await use_case.execute(
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                title_generation=ChatTitleGenerationSettings(
                    title_generation_model_enabled=True,
                    title_generation_model_id="model-a",
                ),
            )
        )

        assert result.setting.chat.title_generation.title_generation_model_id == "provider-a/model-a"

    @pytest.mark.asyncio
    async def test_explicit_provider_title_generation_model_is_preserved_without_registry(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        result = await use_case.execute(
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                title_generation=ChatTitleGenerationSettings(
                    title_generation_model_enabled=True,
                    title_generation_model_id="provider-a/model-a",
                ),
            )
        )

        assert result.setting.chat.title_generation.title_generation_model_id == "provider-a/model-a"
