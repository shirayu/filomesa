"""Integration tests for media inventory list queries."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession
from filomesa.infrastructure.database.media_models import (
    ChatMessageMediaAssetModel,
    MediaAssetModel,
    MediaVariantModel,
)
from filomesa.infrastructure.database.repositories.media_asset import MediaAssetRepositoryImpl
from tests.integration.conftest import create_test_user


async def _insert_asset(
    db_session: AsyncSession,
    *,
    user_id: uuid.UUID,
    purpose: MediaPurpose,
    filename: str,
    source_size: int,
    created_at: datetime,
    variant_sizes: tuple[int, ...],
) -> uuid.UUID:
    asset_id = uuid.uuid4()
    db_session.add(
        MediaAssetModel(
            id=asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=purpose,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename=filename,
            source_size_bytes=source_size,
            created_at=created_at,
            expires_at=None,
        )
    )
    kinds = (MediaVariantKind.ORIGINAL, MediaVariantKind.RESIZED, MediaVariantKind.THUMBNAIL)
    for kind, size in zip(kinds, variant_sizes, strict=False):
        db_session.add(
            MediaVariantModel(
                media_asset_id=asset_id,
                purpose=purpose,
                kind=kind,
                storage_key=f"media/{user_id}/{asset_id}/{kind.value}",
                content_type="image/avif" if purpose is MediaPurpose.VISION else "application/pdf",
                size_bytes=size,
                image_properties={"width": 100, "height": 100} if purpose is MediaPurpose.VISION else None,
            )
        )
    await db_session.flush()
    return asset_id


async def _reference_asset_from_session(
    db_session: AsyncSession,
    *,
    user_id: uuid.UUID,
    asset_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    message_id = uuid.uuid4()
    part_id = uuid.uuid4()
    db_session.add(
        ChatMessage(
            id=message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.USER,
            parts=[],
            text_content="",
            created_at=datetime.now(UTC),
        )
    )
    db_session.add(
        ChatMessageMediaAssetModel(
            chat_message_id=message_id,
            part_id=part_id,
            media_asset_id=asset_id,
        )
    )
    await db_session.flush()


@pytest.mark.asyncio
async def test_list_filters_sorts_and_counts_distinct_sessions(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    vision_id = await _insert_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="zebra.jpg",
        source_size=300,
        created_at=now,
        variant_sizes=(100, 80, 20),
    )
    document_id = await _insert_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.DOCUMENT,
        filename="alpha.pdf",
        source_size=500,
        created_at=now - timedelta(minutes=1),
        variant_sizes=(400,),
    )
    session_ids = (uuid.uuid4(), uuid.uuid4())
    for session_id in session_ids:
        db_session.add(
            ChatSession(
                id=session_id,
                user_id=user_id,
                title="media",
                created_at=now,
                last_activity=now,
            )
        )
    await db_session.flush()
    await _reference_asset_from_session(
        db_session,
        user_id=user_id,
        asset_id=vision_id,
        session_id=session_ids[0],
    )
    await _reference_asset_from_session(
        db_session,
        user_id=user_id,
        asset_id=vision_id,
        session_id=session_ids[0],
    )
    await _reference_asset_from_session(
        db_session,
        user_id=user_id,
        asset_id=vision_id,
        session_id=session_ids[1],
    )
    repository = MediaAssetRepositoryImpl(db_session)

    rows = await repository.list_by_owner(user_id, sort="name_asc", limit=10, offset=0)
    vision_rows = await repository.list_by_owner(
        user_id,
        purpose="vision",
        sort="size_desc",
        limit=10,
        offset=0,
    )
    summary = await repository.get_summary_by_owner(user_id)

    assert [row[0].id for row in rows] == [document_id, vision_id]
    assert vision_rows[0][0].id == vision_id
    assert vision_rows[0][1:] == (2, True)
    assert summary["in_use_count"] == 1
    assert summary["unreferenced_count"] == 1


@pytest.mark.asyncio
async def test_list_by_owner_returns_empty_without_batch_fetch(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    repository = MediaAssetRepositoryImpl(db_session)

    rows = await repository.list_by_owner(user_id, limit=10, offset=0)

    assert rows == []


@pytest.mark.asyncio
async def test_summary_aggregates_assets_without_variant_multiplication(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    await _insert_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="image.jpg",
        source_size=300,
        created_at=now,
        variant_sizes=(100, 80, 20),
    )
    await _insert_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.DOCUMENT,
        filename="document.pdf",
        source_size=500,
        created_at=now,
        variant_sizes=(400,),
    )
    repository = MediaAssetRepositoryImpl(db_session)

    summary = await repository.get_summary_by_owner(user_id)
    vision_summary = await repository.get_summary_by_owner(user_id, purpose="vision")

    assert summary == {
        "total_source_size_bytes": 800,
        "total_original_variant_size_bytes": 500,
        "total_stored_size_bytes": 600,
        "total_variants_count": 4,
        "temporary_count": 0,
        "in_use_count": 0,
        "unreferenced_count": 2,
        "vision_count": 1,
        "audio_count": 0,
        "document_count": 1,
    }
    assert vision_summary["total_source_size_bytes"] == 300
    assert vision_summary["vision_count"] == 1
    assert vision_summary["document_count"] == 0


@pytest.mark.asyncio
async def test_list_by_owner_filters_by_status(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    referenced_id = await _insert_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="referenced.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(100,),
    )
    unreferenced_id = await _insert_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.DOCUMENT,
        filename="unreferenced.pdf",
        source_size=200,
        created_at=now - timedelta(minutes=1),
        variant_sizes=(200,),
    )
    session_id = uuid.uuid4()
    db_session.add(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="media",
            created_at=now,
            last_activity=now,
        )
    )
    await db_session.flush()
    await _reference_asset_from_session(
        db_session,
        user_id=user_id,
        asset_id=referenced_id,
        session_id=session_id,
    )
    repository = MediaAssetRepositoryImpl(db_session)

    in_use_rows = await repository.list_by_owner(user_id, status="in_use", limit=10, offset=0)
    unreferenced_rows = await repository.list_by_owner(user_id, status="unreferenced", limit=10, offset=0)
    in_use_summary = await repository.get_summary_by_owner(user_id, status="in_use")
    unreferenced_summary = await repository.get_summary_by_owner(user_id, status="unreferenced")

    assert [row[0].id for row in in_use_rows] == [referenced_id]
    assert [row[0].id for row in unreferenced_rows] == [unreferenced_id]
    assert in_use_summary["in_use_count"] == 1
    assert in_use_summary["unreferenced_count"] == 0
    assert unreferenced_summary["in_use_count"] == 0
    assert unreferenced_summary["unreferenced_count"] == 1


@pytest.mark.asyncio
async def test_list_by_owner_skips_asset_deleted_between_query_and_fetch(db_session: AsyncSession) -> None:
    """A row returned by the list query but gone by the batch fetch (race) is silently skipped."""
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    asset_id = await _insert_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="racy.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(100,),
    )
    repository = MediaAssetRepositoryImpl(db_session)

    with patch.object(repository, "_get_many_by_id", AsyncMock(return_value={})) as mocked_get_many_by_id:
        rows = await repository.list_by_owner(user_id, limit=10, offset=0)

    mocked_get_many_by_id.assert_awaited_once_with(user_id, [asset_id])
    assert rows == []


@pytest.mark.asyncio
async def test_list_by_owner_query_count_is_fixed_regardless_of_page_size(db_session: AsyncSession) -> None:
    """asset/variant batch fetch stays at a fixed query count independent of the number of page rows."""
    from typing import Any

    from sqlalchemy import event
    from sqlalchemy.ext.asyncio import AsyncConnection

    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    for index in range(5):
        await _insert_asset(
            db_session,
            user_id=user_id,
            purpose=MediaPurpose.VISION,
            filename=f"asset-{index}.jpg",
            source_size=100,
            created_at=now - timedelta(minutes=index),
            variant_sizes=(50, 20),
        )
    repository = MediaAssetRepositoryImpl(db_session)

    assert isinstance(db_session.bind, AsyncConnection)
    sync_connection = db_session.bind.sync_connection
    assert sync_connection is not None

    async def _list_with_query_count(*, limit: int) -> tuple[list[tuple[Any, int, bool]], int]:
        query_count = 0

        def _listener(
            _connection: Any,
            _cursor: Any,
            _statement: str,
            _parameters: Any,
            _context: Any,
            _executemany: bool,
        ) -> None:
            nonlocal query_count
            query_count += 1

        assert sync_connection is not None
        event.listen(sync_connection, "before_cursor_execute", _listener)
        try:
            rows = await repository.list_by_owner(user_id, limit=limit, offset=0)
        finally:
            event.remove(sync_connection, "before_cursor_execute", _listener)
        return rows, query_count

    one_row, one_row_query_count = await _list_with_query_count(limit=1)
    many_rows, many_rows_query_count = await _list_with_query_count(limit=5)

    assert len(one_row) == 1
    assert len(many_rows) == 5
    assert one_row_query_count == many_rows_query_count
