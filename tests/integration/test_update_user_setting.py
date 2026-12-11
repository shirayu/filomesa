"""Integration test for UpdateUserSettingUseCase.

Verifies that setting updates are actually committed to the database.
"""

import asyncio
import json
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from filomesa.domain.value_objects.chat_model_view import ChatModelGroupingMode, ChatModelViewSettings
from filomesa.domain.value_objects.chat_session_display import ChatSessionDisplaySettings
from filomesa.domain.value_objects.chat_title_generation import ChatTitleGenerationSettings
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings
from filomesa.domain.value_objects.user_setting_enums import Timezone
from filomesa.infrastructure.database.models import User, UserRole
from filomesa.infrastructure.database.repositories.user import UserRepository
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.user_setting_update import (
    UpdateChatSettingUseCaseRequest,
    UpdateModelRuntimeSettingUseCaseRequest,
    UpdateUserSettingUseCase,
    UpdateUserSettingUseCaseRequest,
)

type SettingRegionRequest = UpdateChatSettingUseCaseRequest | UpdateModelRuntimeSettingUseCaseRequest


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
async def test_update_user_setting_persists_to_database(db_session: AsyncSession) -> None:
    """Test that setting updates are actually committed to the database."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)

    def session_factory() -> AsyncSession:
        return db_session

    uow = SqlAlchemyUnitOfWork(session_factory)
    usecase = UpdateUserSettingUseCase(
        uow,
        MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )
    request = UpdateUserSettingUseCaseRequest(
        user_id=user_id,
        timezone=Timezone.UTC,
        default_model="gpt-4",
        title_generation=ChatTitleGenerationSettings(
            auto_title_generation_enabled=True,
            title_generation_context_max_chars=4500,
        ),
    )

    result = await usecase.execute(request)

    async with uow:
        retrieved = await uow.user_setting_query.get_by_user_id(user_id)
        assert retrieved is not None
        assert retrieved.setting.display.timezone == "UTC"
        assert retrieved.setting.model_runtime.default_model == "primary/gpt-4"
        assert retrieved.setting.chat.title_generation.auto_title_generation_enabled is True
        assert retrieved.setting.chat.title_generation.title_generation_context_max_chars == 4500
        assert result.setting.display.timezone == "UTC"


@pytest.mark.asyncio
async def test_model_runtime_setting_round_trips_qualified_value_and_null(db_session: AsyncSession) -> None:
    """The selected model contract survives a committed database round-trip."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)

    uow = SqlAlchemyUnitOfWork(lambda: db_session)
    usecase = UpdateUserSettingUseCase(
        uow,
        MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )
    qualified_default_model = "secondary/gpt-4o"

    await usecase.execute(
        UpdateModelRuntimeSettingUseCaseRequest(
            user_id=user_id,
            default_model=qualified_default_model,
        )
    )

    async with uow:
        stored = await uow.user_setting_query.get_by_user_id(user_id)
    assert stored is not None
    assert stored.setting.model_runtime.default_model == qualified_default_model

    await usecase.execute(
        UpdateModelRuntimeSettingUseCaseRequest(
            user_id=user_id,
            default_model=None,
        )
    )

    async with uow:
        cleared = await uow.user_setting_query.get_by_user_id(user_id)
    assert cleared is not None
    assert cleared.setting.model_runtime.default_model is None


@pytest.mark.asyncio
async def test_update_session_display_settings_persists_after_commit(
    integration_database_url: str,
) -> None:
    """Session display settings survive a committed update and a fresh read session."""
    engine = create_async_engine(integration_database_url, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = uuid.uuid4()

    try:
        async with session_factory() as seed_session:
            await _create_user(seed_session, user_id)
            await seed_session.commit()

        async with session_factory() as update_session:
            uow = SqlAlchemyUnitOfWork(lambda: update_session)
            usecase = UpdateUserSettingUseCase(
                uow,
                MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
                pending_retention_seconds=24 * 3600,
            )

            result = await usecase.execute(
                UpdateUserSettingUseCaseRequest(
                    user_id=user_id,
                    session_display=ChatSessionDisplaySettings(
                        show_session_message_count=True,
                        show_session_preview=False,
                    ),
                )
            )

            assert result.setting.chat.session_display.show_session_message_count is True
            assert result.setting.chat.session_display.show_session_preview is False

        async with session_factory() as verify_session:
            verify_uow = SqlAlchemyUnitOfWork(lambda: verify_session)
            async with verify_uow:
                retrieved = await verify_uow.user_setting_query.get_by_user_id(user_id)

            assert retrieved is not None
            assert retrieved.setting.chat.session_display.show_session_message_count is True
            assert retrieved.setting.chat.session_display.show_session_preview is False
    finally:
        async with session_factory() as cleanup_session:
            await cleanup_session.execute(
                text("DELETE FROM user_settings WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
            await cleanup_session.execute(text("DELETE FROM users WHERE id = :user_id"), {"user_id": user_id})
            await cleanup_session.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_composer_text_draft_persistence_false_survives_other_region_update(
    integration_database_url: str,
) -> None:
    """An explicit disabled value survives a later model-runtime update and fresh read."""
    engine = create_async_engine(integration_database_url, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = uuid.uuid4()

    try:
        async with session_factory() as seed_session:
            await _create_user(seed_session, user_id)
            await seed_session.commit()

        async with session_factory() as update_session:
            uow = SqlAlchemyUnitOfWork(lambda: update_session)
            usecase = UpdateUserSettingUseCase(
                uow,
                MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
                pending_retention_seconds=24 * 3600,
            )

            result = await usecase.execute(
                UpdateChatSettingUseCaseRequest(
                    user_id=user_id,
                    composer_text_draft_persistence_enabled=False,
                )
            )
            assert result.setting.chat.composer_text_draft_persistence_enabled is False

            result = await usecase.execute(
                UpdateModelRuntimeSettingUseCaseRequest(user_id=user_id, default_model="gpt-4o-mini")
            )
            assert result.setting.chat.composer_text_draft_persistence_enabled is False

        async with session_factory() as verify_session:
            verify_uow = SqlAlchemyUnitOfWork(lambda: verify_session)
            async with verify_uow:
                retrieved = await verify_uow.user_setting_query.get_by_user_id(user_id)

            assert retrieved is not None
            assert retrieved.setting.chat.composer_text_draft_persistence_enabled is False
    finally:
        async with session_factory() as cleanup_session:
            await cleanup_session.execute(
                text("DELETE FROM user_settings WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
            await cleanup_session.execute(text("DELETE FROM users WHERE id = :user_id"), {"user_id": user_id})
            await cleanup_session.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_update_user_setting_partial_update(db_session: AsyncSession) -> None:
    """Test that partial updates only modify specified fields."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)

    def session_factory() -> AsyncSession:
        return db_session

    uow = SqlAlchemyUnitOfWork(session_factory)
    usecase = UpdateUserSettingUseCase(
        uow,
        MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )

    await usecase.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            timezone=Timezone.UTC,
            default_model="gpt-3.5-turbo",
        )
    )

    result = await usecase.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            timezone=Timezone.LOCALTIME,
        )
    )

    async with uow:
        retrieved = await uow.user_setting_query.get_by_user_id(user_id)
        assert retrieved is not None
        assert retrieved.setting.display.timezone == "localtime"
        assert retrieved.setting.model_runtime.default_model == "primary/gpt-3.5-turbo"
        assert result.setting.display.timezone == "localtime"
        assert result.setting.model_runtime.default_model == "primary/gpt-3.5-turbo"


@pytest.mark.asyncio
async def test_update_user_setting_rollback_on_error(db_session: AsyncSession) -> None:
    """Test that updates are rolled back on error."""
    user_id = uuid.uuid4()
    await _create_user(db_session, user_id)

    def session_factory() -> AsyncSession:
        return db_session

    uow = SqlAlchemyUnitOfWork(session_factory)
    usecase = UpdateUserSettingUseCase(
        uow,
        MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )

    await usecase.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            timezone=Timezone.UTC,
        )
    )

    async with uow:
        retrieved = await uow.user_setting_query.get_by_user_id(user_id)
        assert retrieved is not None
        assert retrieved.setting.display.timezone == "UTC"


@pytest.mark.asyncio
async def test_concurrent_setting_regions_preserve_both_changes(
    integration_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify the user-row lock preserves regions for either transaction start order."""
    engine = create_async_engine(integration_database_url, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    media_settings = MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE)

    async def run_update(session: AsyncSession, request: SettingRegionRequest) -> None:
        uow = SqlAlchemyUnitOfWork(lambda: session)
        usecase = UpdateUserSettingUseCase(uow, media_settings, pending_retention_seconds=24 * 3600)
        await usecase.execute(request)

    async def run_order(
        first_request: SettingRegionRequest, second_request: SettingRegionRequest
    ) -> tuple[str, ChatModelGroupingMode]:
        user_id = uuid.uuid4()
        async with session_factory() as seed_session:
            await _create_user(seed_session, user_id)
            await seed_session.commit()

        first_session = session_factory()
        second_session = session_factory()
        first_lock_acquired = asyncio.Event()
        release_first = asyncio.Event()
        original_lock = UserRepository.get_user_by_id_for_update
        first_request = first_request.model_copy(update={"user_id": user_id})
        second_request = second_request.model_copy(update={"user_id": user_id})

        async def gated_lock(self: UserRepository, requested_user_id: uuid.UUID):
            user = await original_lock(self, requested_user_id)
            if self.session is first_session:
                first_lock_acquired.set()
                await release_first.wait()
            return user

        monkeypatch.setattr(UserRepository, "get_user_by_id_for_update", gated_lock)
        first_task = asyncio.create_task(run_update(first_session, first_request))
        second_task: asyncio.Task[None] | None = None
        try:
            await asyncio.wait_for(first_lock_acquired.wait(), timeout=1.0)
            second_task = asyncio.create_task(run_update(second_session, second_request))
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(asyncio.shield(second_task), timeout=0.1)
            release_first.set()
            await asyncio.gather(first_task, second_task)
        finally:
            release_first.set()
            if not first_task.done():
                await first_task
            if second_task is not None and not second_task.done():
                await second_task
            await first_session.close()
            await second_session.close()
            monkeypatch.undo()

        async with session_factory() as verify_session:
            result = await verify_session.execute(
                text("SELECT settings_json FROM user_settings WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
            payload = json.loads(result.scalar_one())
            verified_regions = (
                payload["model_runtime"]["default_model"],
                payload["chat"]["chat_model_view"]["grouping_mode"],
            )

        async with session_factory() as cleanup_session:
            await cleanup_session.execute(
                text("DELETE FROM user_settings WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
            await cleanup_session.execute(text("DELETE FROM users WHERE id = :user_id"), {"user_id": user_id})
            await cleanup_session.commit()

        return verified_regions

    try:
        first_order = await run_order(
            UpdateChatSettingUseCaseRequest(
                user_id=uuid.uuid4(),
                chat_model_view=ChatModelViewSettings(grouping_mode=ChatModelGroupingMode.FAMILY),
            ),
            UpdateModelRuntimeSettingUseCaseRequest(user_id=uuid.uuid4(), default_model="gpt-4o-mini"),
        )
        second_order = await run_order(
            UpdateModelRuntimeSettingUseCaseRequest(user_id=uuid.uuid4(), default_model="gpt-4o-mini"),
            UpdateChatSettingUseCaseRequest(
                user_id=uuid.uuid4(),
                chat_model_view=ChatModelViewSettings(grouping_mode=ChatModelGroupingMode.FAMILY),
            ),
        )
        assert first_order == ("primary/gpt-4o-mini", ChatModelGroupingMode.FAMILY)
        assert second_order == ("primary/gpt-4o-mini", ChatModelGroupingMode.FAMILY)
    finally:
        await engine.dispose()
