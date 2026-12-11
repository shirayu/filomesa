"""Tests for UserSettingRepositoryImpl persistence compatibility."""

import json
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_parameter_view import ChatParameterViewSettings
from filomesa.domain.value_objects.chat_params import ChatParameterKey
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_setting_enums import ChatExportScope, Timezone
from filomesa.domain.value_objects.user_settings_groups import (
    ChatSettingsGroup,
    DisplaySettingsGroup,
    ModelRuntimeSettingsGroup,
)
from filomesa.infrastructure.database.models import User, UserRole
from filomesa.infrastructure.database.models import UserSetting as UserSettingRow
from filomesa.infrastructure.database.repositories.user_setting import UserSettingRepositoryImpl


@pytest.mark.asyncio
async def test_update_user_setting_not_found(db_session: AsyncSession) -> None:
    """Update should raise ValueError when user setting does not exist."""
    repo = UserSettingRepositoryImpl(db_session)
    non_existent_user_id = uuid.uuid4()

    setting = UserSetting(
        user_id=non_existent_user_id,
        model_preferences={},
    )

    with pytest.raises(ValueError, match=f"User setting not found for user_id: {non_existent_user_id}"):
        await repo.update(setting)


async def _create_user(db_session: AsyncSession, user_id: uuid.UUID) -> None:
    db_session.add(
        User(
            id=user_id,
            username=f"user_{user_id.hex[:8]}",
            email=f"user_{user_id.hex[:8]}@example.com",
            role=UserRole.USER,
            is_active=True,
        )
    )
    await db_session.flush()


@pytest.mark.asyncio
@pytest.mark.parametrize("stored_json", ["{}", '{"timezone":"UTC"}', "not json"])
async def test_get_user_setting_fails_closed_on_invalid_persisted_json(
    db_session: AsyncSession,
    stored_json: str,
) -> None:
    """Invalid persisted shapes fail closed instead of being silently reset to defaults."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)
    db_session.add(UserSettingRow(user_id=user_id, settings_json=stored_json))
    await db_session.flush()
    repo = UserSettingRepositoryImpl(db_session)

    with pytest.raises(AppException) as exc_info:
        await repo.get_by_user_id(user_id)
    assert exc_info.value.error_code == DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED

    row = (await db_session.execute(select(UserSettingRow).where(UserSettingRow.user_id == user_id))).scalar_one()
    assert row.settings_json == stored_json


@pytest.mark.asyncio
async def test_get_user_setting_reads_full_json_without_normalization(db_session: AsyncSession) -> None:
    """Full UserSetting JSON is the persistence contract."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)
    setting = UserSetting(
        user_id=user_id,
        display=DisplaySettingsGroup(timezone=Timezone.UTC),
        model_runtime=ModelRuntimeSettingsGroup(default_model="gpt-4"),
    )
    db_session.add(UserSettingRow(user_id=user_id, settings_json=setting.model_dump_json()))
    await db_session.flush()
    repo = UserSettingRepositoryImpl(db_session)

    result = await repo.get_by_user_id(user_id)

    assert result is not None
    assert result.setting == setting


@pytest.mark.asyncio
async def test_get_user_setting_fills_missing_session_open_scroll_position(
    db_session: AsyncSession,
) -> None:
    """Existing valid setting JSON receives the new field's domain default."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)
    stored_setting = UserSetting(user_id=user_id, display=DisplaySettingsGroup(timezone=Timezone.UTC))
    stored_payload = json.loads(stored_setting.model_dump_json())
    stored_payload["chat"]["session_display"].pop("session_open_scroll_position")
    db_session.add(UserSettingRow(user_id=user_id, settings_json=json.dumps(stored_payload)))
    await db_session.flush()
    repo = UserSettingRepositoryImpl(db_session)

    result = await repo.get_by_user_id(user_id)

    assert result is not None
    assert result.setting.chat.session_display.session_open_scroll_position == "top"


@pytest.mark.asyncio
async def test_clear_default_model_for_provider_clears_matching_and_skips_unrelated_rows(
    db_session: AsyncSession,
) -> None:
    provider_user_id = uuid.uuid4()
    unrelated_user_id = uuid.uuid4()
    for user_id in (provider_user_id, unrelated_user_id):
        await _create_user(db_session, user_id)
    db_session.add_all(
        [
            UserSettingRow(
                user_id=provider_user_id,
                settings_json=UserSetting(
                    user_id=provider_user_id,
                    model_runtime=ModelRuntimeSettingsGroup(default_model="provider-a/model-a"),
                ).model_dump_json(),
            ),
            UserSettingRow(
                user_id=unrelated_user_id,
                settings_json=UserSetting(
                    user_id=unrelated_user_id,
                    model_runtime=ModelRuntimeSettingsGroup(default_model="provider-b/model-b"),
                ).model_dump_json(),
            ),
        ]
    )
    await db_session.flush()

    await UserSettingRepositoryImpl(db_session).clear_default_model_for_provider("provider-a")
    await db_session.flush()

    rows = (await db_session.execute(select(UserSettingRow))).scalars().all()
    persisted = {row.user_id: row.settings_json for row in rows}
    assert UserSetting.model_validate_json(persisted[provider_user_id]).model_runtime.default_model is None
    assert (
        UserSetting.model_validate_json(persisted[unrelated_user_id]).model_runtime.default_model
        == "provider-b/model-b"
    )


@pytest.mark.asyncio
async def test_clear_default_model_for_provider_fails_closed_on_invalid_row(
    db_session: AsyncSession,
) -> None:
    """An unmigrated/invalid row aborts the maintenance sweep instead of being silently skipped."""
    provider_user_id = uuid.uuid4()
    invalid_user_id = uuid.uuid4()
    for user_id in (provider_user_id, invalid_user_id):
        await _create_user(db_session, user_id)
    db_session.add_all(
        [
            UserSettingRow(
                user_id=provider_user_id,
                settings_json=UserSetting(
                    user_id=provider_user_id,
                    model_runtime=ModelRuntimeSettingsGroup(default_model="provider-a/model-a"),
                ).model_dump_json(),
            ),
            UserSettingRow(user_id=invalid_user_id, settings_json="not-json"),
        ]
    )
    await db_session.flush()

    with pytest.raises(AppException) as exc_info:
        await UserSettingRepositoryImpl(db_session).clear_default_model_for_provider("provider-a")
    assert exc_info.value.error_code == DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED

    rows = (await db_session.execute(select(UserSettingRow))).scalars().all()
    persisted = {row.user_id: row.settings_json for row in rows}
    assert (
        UserSetting.model_validate_json(persisted[provider_user_id]).model_runtime.default_model == "provider-a/model-a"
    )
    assert persisted[invalid_user_id] == "not-json"


@pytest.mark.asyncio
async def test_get_user_setting_fills_missing_chat_export_scope(
    db_session: AsyncSession,
) -> None:
    """Existing valid setting JSON receives the full-tree export default."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)
    stored_setting = UserSetting(user_id=user_id, display=DisplaySettingsGroup(timezone=Timezone.UTC))
    stored_payload = json.loads(stored_setting.model_dump_json())
    stored_payload["chat"]["export"].pop("chat_export_scope")
    db_session.add(UserSettingRow(user_id=user_id, settings_json=json.dumps(stored_payload)))
    await db_session.flush()
    repo = UserSettingRepositoryImpl(db_session)

    result = await repo.get_by_user_id(user_id)

    assert result is not None
    assert result.setting.chat.export.chat_export_scope == ChatExportScope.FULL_TREE

    await repo.update(result.setting)
    row = (await db_session.execute(select(UserSettingRow).where(UserSettingRow.user_id == user_id))).scalar_one()
    persisted_payload = json.loads(row.settings_json)
    assert persisted_payload["chat"]["export"]["chat_export_scope"] == ChatExportScope.FULL_TREE.value


@pytest.mark.asyncio
async def test_get_user_setting_fills_missing_composer_text_draft_persistence(
    db_session: AsyncSession,
) -> None:
    """Existing valid setting JSON receives the enabled draft persistence default."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)
    stored_setting = UserSetting(user_id=user_id, display=DisplaySettingsGroup(timezone=Timezone.UTC))
    stored_payload = json.loads(stored_setting.model_dump_json())
    stored_payload["chat"].pop("composer_text_draft_persistence_enabled")
    db_session.add(UserSettingRow(user_id=user_id, settings_json=json.dumps(stored_payload)))
    await db_session.flush()
    repo = UserSettingRepositoryImpl(db_session)

    result = await repo.get_by_user_id(user_id)

    assert result is not None
    assert result.setting.chat.composer_text_draft_persistence_enabled is True

    await repo.update(result.setting)
    row = (await db_session.execute(select(UserSettingRow).where(UserSettingRow.user_id == user_id))).scalar_one()
    persisted_payload = json.loads(row.settings_json)
    assert persisted_payload["chat"]["composer_text_draft_persistence_enabled"] is True


@pytest.mark.asyncio
async def test_get_user_setting_fills_missing_reasoning_effort_default(
    db_session: AsyncSession,
) -> None:
    """Existing valid setting JSON receives a null reasoning effort default."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)
    stored_setting = UserSetting(user_id=user_id, display=DisplaySettingsGroup(timezone=Timezone.UTC))
    stored_payload = json.loads(stored_setting.model_dump_json())
    stored_payload["chat"].pop("reasoning_effort_default")
    db_session.add(UserSettingRow(user_id=user_id, settings_json=json.dumps(stored_payload)))
    await db_session.flush()
    repo = UserSettingRepositoryImpl(db_session)

    result = await repo.get_by_user_id(user_id)

    assert result is not None
    assert result.setting.chat.reasoning_effort_default is None


@pytest.mark.asyncio
async def test_get_user_setting_fills_missing_auto_save_workflow_execution_history_enabled(
    db_session: AsyncSession,
) -> None:
    """Existing valid setting JSON (predating this field) receives the default-OFF auto-save flag."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)
    stored_setting = UserSetting(user_id=user_id, display=DisplaySettingsGroup(timezone=Timezone.UTC))
    stored_payload = json.loads(stored_setting.model_dump_json())
    stored_payload["chat"].pop("auto_save_workflow_execution_history_enabled")
    db_session.add(UserSettingRow(user_id=user_id, settings_json=json.dumps(stored_payload)))
    await db_session.flush()
    repo = UserSettingRepositoryImpl(db_session)

    result = await repo.get_by_user_id(user_id)

    assert result is not None
    assert result.setting.chat.auto_save_workflow_execution_history_enabled is False

    await repo.update(result.setting)
    row = (await db_session.execute(select(UserSettingRow).where(UserSettingRow.user_id == user_id))).scalar_one()
    persisted_payload = json.loads(row.settings_json)
    assert persisted_payload["chat"]["auto_save_workflow_execution_history_enabled"] is False


@pytest.mark.asyncio
async def test_get_user_setting_fills_missing_session_display_defaults(
    db_session: AsyncSession,
) -> None:
    """Existing valid setting JSON receives disabled session display defaults."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)
    stored_setting = UserSetting(user_id=user_id, display=DisplaySettingsGroup(timezone=Timezone.UTC))
    stored_payload = json.loads(stored_setting.model_dump_json())
    stored_payload["chat"]["session_display"].pop("show_session_message_count")
    stored_payload["chat"]["session_display"].pop("show_session_preview")
    db_session.add(UserSettingRow(user_id=user_id, settings_json=json.dumps(stored_payload)))
    await db_session.flush()
    repo = UserSettingRepositoryImpl(db_session)

    result = await repo.get_by_user_id(user_id)

    assert result is not None
    assert result.setting.chat.session_display.show_session_message_count is False
    assert result.setting.chat.session_display.show_session_preview is False


@pytest.mark.asyncio
async def test_get_user_setting_fills_missing_chat_parameter_view(
    db_session: AsyncSession,
) -> None:
    """Existing valid setting JSON receives an empty pinned-parameter default."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)
    stored_setting = UserSetting(user_id=user_id, display=DisplaySettingsGroup(timezone=Timezone.UTC))
    stored_payload = json.loads(stored_setting.model_dump_json())
    stored_payload["chat"].pop("chat_parameter_view")
    db_session.add(UserSettingRow(user_id=user_id, settings_json=json.dumps(stored_payload)))
    await db_session.flush()
    repo = UserSettingRepositoryImpl(db_session)

    result = await repo.get_by_user_id(user_id)

    assert result is not None
    assert result.setting.chat.chat_parameter_view.pinned_parameters == []


@pytest.mark.asyncio
async def test_get_user_settings_by_user_ids_returns_empty_for_no_ids(db_session: AsyncSession) -> None:
    """Batch lookup short-circuits without querying when given no user ids."""
    repo = UserSettingRepositoryImpl(db_session)

    result = await repo.get_by_user_ids([])

    assert result == {}


@pytest.mark.asyncio
async def test_get_user_settings_by_user_ids_loads_multiple_in_one_query(db_session: AsyncSession) -> None:
    """Batch lookup returns a result keyed by user id for each stored setting."""
    user_id_a = uuid.uuid4()
    user_id_b = uuid.uuid4()
    await _create_user(db_session, user_id_a)
    await _create_user(db_session, user_id_b)
    setting_a = UserSetting(user_id=user_id_a, display=DisplaySettingsGroup(timezone=Timezone.UTC))
    setting_b = UserSetting(user_id=user_id_b, model_runtime=ModelRuntimeSettingsGroup(default_model="gpt-4"))
    db_session.add(UserSettingRow(user_id=user_id_a, settings_json=setting_a.model_dump_json()))
    db_session.add(UserSettingRow(user_id=user_id_b, settings_json=setting_b.model_dump_json()))
    await db_session.flush()
    repo = UserSettingRepositoryImpl(db_session)

    result = await repo.get_by_user_ids([user_id_a, user_id_b])

    assert set(result.keys()) == {user_id_a, user_id_b}
    assert result[user_id_a].setting == setting_a
    assert result[user_id_b].setting == setting_b


@pytest.mark.asyncio
async def test_get_user_settings_by_user_ids_fails_closed_on_invalid_persisted_json(db_session: AsyncSession) -> None:
    """Batch lookup fails closed on invalid persisted shapes the same way single lookup does."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)
    db_session.add(UserSettingRow(user_id=user_id, settings_json="not json"))
    await db_session.flush()
    repo = UserSettingRepositoryImpl(db_session)

    with pytest.raises(AppException) as exc_info:
        await repo.get_by_user_ids([user_id])
    assert exc_info.value.error_code == DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED

    row = (await db_session.execute(select(UserSettingRow).where(UserSettingRow.user_id == user_id))).scalar_one()
    assert row.settings_json == "not json"


@pytest.mark.asyncio
async def test_update_user_setting_round_trips_pinned_parameter_order(db_session: AsyncSession) -> None:
    """The command repository persists and reads back pinned parameter order verbatim."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)
    repo = UserSettingRepositoryImpl(db_session)
    view = ChatParameterViewSettings(
        pinned_parameters=[ChatParameterKey.SEED, ChatParameterKey.TEMPERATURE, ChatParameterKey.TOP_P]
    )
    setting = UserSetting(user_id=user_id, chat=ChatSettingsGroup(chat_parameter_view=view))

    await repo.create(setting)
    await db_session.flush()

    result = await repo.get_by_user_id(user_id)

    assert result is not None
    assert result.setting.chat.chat_parameter_view.pinned_parameters == [
        ChatParameterKey.SEED,
        ChatParameterKey.TEMPERATURE,
        ChatParameterKey.TOP_P,
    ]


@pytest.mark.asyncio
async def test_legacy_remote_change_awareness_is_dropped_by_full_write(db_session: AsyncSession) -> None:
    """Unknown legacy keys are ignored on read and omitted from the next full write."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)
    db_session.add(
        UserSettingRow(
            user_id=user_id,
            settings_json=json.dumps(
                {
                    "user_id": str(user_id),
                    "display": {"timezone": "UTC"},
                    "remote_change_awareness": "off",
                }
            ),
        )
    )
    await db_session.flush()
    repo = UserSettingRepositoryImpl(db_session)

    result = await repo.get_by_user_id(user_id)

    assert result is not None
    assert result.setting.display.timezone == "UTC"
    assert "remote_change_awareness" not in result.setting.__class__.model_fields

    await repo.update(result.setting)
    row = (await db_session.execute(select(UserSettingRow).where(UserSettingRow.user_id == user_id))).scalar_one()
    stored_payload = json.loads(row.settings_json)
    assert stored_payload["display"]["timezone"] == "UTC"
    assert "remote_change_awareness" not in stored_payload

    readback = await repo.get_by_user_id(user_id)
    assert readback is not None
    assert readback.setting.display.timezone == "UTC"
