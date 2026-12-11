"""SQLAlchemy media asset aggregate repository."""

from collections.abc import Sequence
from typing import Any, cast

from sqlalchemy import asc, desc, exists, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.repositories.media_asset_repository import (
    MediaAssetCommandRepositoryInterface,
    MediaAssetListRepositoryInterface,
    MediaAssetLockRepositoryInterface,
    MediaAssetRepositoryInterface,
)
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import (
    AudioProperties,
    ImageProperties,
    MediaAssetPartMetadata,
    MediaAssetState,
    MediaPurpose,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.database.chat_models import ChatMessage
from filomesa.infrastructure.database.media_models import (
    ChatMessageMediaAssetModel,
    MediaAssetModel,
    MediaVariantModel,
)
from filomesa.infrastructure.database.repositories.media_asset_part_metadata import load_part_metadata
from filomesa.infrastructure.database.repositories.media_asset_summary import aggregate_media_summary


class MediaAssetRepositoryImpl(
    MediaAssetRepositoryInterface,
    MediaAssetCommandRepositoryInterface,
    MediaAssetLockRepositoryInterface,
    MediaAssetListRepositoryInterface,
):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def create(self, asset: MediaAsset) -> MediaAsset:
        self._session.add(
            MediaAssetModel(
                id=asset.id,
                owner_user_id=asset.owner_user_id,
                source=asset.source,
                purpose=asset.purpose,
                processing_source=asset.processing_source,
                state=asset.state,
                original_filename=asset.original_filename,
                source_size_bytes=asset.source_size_bytes,
                created_at=asset.created_at,
                expires_at=asset.expires_at,
            )
        )
        for variant in asset.variants:
            self._session.add(
                MediaVariantModel(
                    media_asset_id=asset.id,
                    purpose=variant.purpose,
                    kind=variant.kind,
                    storage_key=variant.storage_key.to_wire_value(),
                    content_type=variant.content_type,
                    size_bytes=variant.size_bytes,
                    image_properties=(
                        variant.image_properties.model_dump(mode="json") if variant.image_properties else None
                    ),
                    audio_properties=(
                        variant.audio_properties.model_dump(mode="json") if variant.audio_properties else None
                    ),
                )
            )
        await self._session.flush()
        return asset

    async def get_by_id(self, owner_user_id: UserId, media_asset_id: MediaAssetId) -> MediaAsset | None:
        return await self._get_by_id(owner_user_id, media_asset_id, for_update=False)

    async def get_part_metadata_by_ids(
        self,
        owner_user_id: UserId,
        media_asset_ids: Sequence[MediaAssetId],
    ) -> dict[MediaAssetId, MediaAssetPartMetadata]:
        return await load_part_metadata(self._session, owner_user_id, media_asset_ids)

    async def get_by_id_for_update(self, owner_user_id: UserId, media_asset_id: MediaAssetId) -> MediaAsset | None:
        return await self._get_by_id(owner_user_id, media_asset_id, for_update=True)

    async def _get_by_id(
        self,
        owner_user_id: UserId,
        media_asset_id: MediaAssetId,
        *,
        for_update: bool,
    ) -> MediaAsset | None:
        statement = select(MediaAssetModel).where(
            MediaAssetModel.owner_user_id == owner_user_id,
            MediaAssetModel.id == media_asset_id,
        )
        if for_update:
            statement = statement.with_for_update()
        result = await self._session.execute(statement)
        db_asset = result.scalar_one_or_none()
        if db_asset is None:
            return None
        variants_result = await self._session.execute(
            select(MediaVariantModel).where(MediaVariantModel.media_asset_id == media_asset_id)
        )
        variants = [
            MediaVariant(
                purpose=item.purpose,
                kind=item.kind,
                storage_key=MediaObjectKey.parse(item.storage_key),
                content_type=item.content_type,
                size_bytes=item.size_bytes,
                image_properties=ImageProperties.model_validate(item.image_properties)
                if item.image_properties
                else None,
                audio_properties=AudioProperties.model_validate(item.audio_properties)
                if item.audio_properties
                else None,
            )
            for item in variants_result.scalars().all()
        ]
        return MediaAsset(
            id=db_asset.id,
            owner_user_id=db_asset.owner_user_id,
            source=db_asset.source,
            purpose=db_asset.purpose,
            processing_source=db_asset.processing_source,
            state=db_asset.state,
            original_filename=db_asset.original_filename,
            source_size_bytes=db_asset.source_size_bytes,
            created_at=db_asset.created_at,
            expires_at=db_asset.expires_at,
            variants=variants,
        )

    def _build_owner_where_clauses(
        self,
        owner_user_id: UserId,
        status: str | None,
        purpose: str | None,
        referenced: Any,
    ) -> list[Any]:
        where_clauses = [
            MediaAssetModel.owner_user_id == owner_user_id,
            cast(Any, MediaAssetModel.state).in_([MediaAssetState.TEMPORARY, MediaAssetState.PERSISTENT]),
        ]
        if status == "temporary":
            where_clauses.append(MediaAssetModel.state == MediaAssetState.TEMPORARY)
        elif status == "in_use":
            where_clauses.extend(
                [
                    MediaAssetModel.state == MediaAssetState.PERSISTENT,
                    referenced,
                ]
            )
        elif status == "unreferenced":
            where_clauses.extend(
                [
                    MediaAssetModel.state == MediaAssetState.PERSISTENT,
                    ~referenced,
                ]
            )
        if purpose in {item.value for item in MediaPurpose}:
            where_clauses.append(MediaAssetModel.purpose == MediaPurpose(purpose))
        return where_clauses

    async def list_by_owner(
        self,
        owner_user_id: UserId,
        *,
        status: str | None = None,
        purpose: str | None = None,
        sort: str = "created_desc",
        limit: int,
        offset: int,
    ) -> list[tuple[MediaAsset, int, bool]]:
        referenced = exists().where(
            cast(Any, ChatMessageMediaAssetModel.media_asset_id) == cast(Any, MediaAssetModel.id)
        )
        referenced_session_count = (
            select(func.count(func.distinct(ChatMessage.session_id)))
            .select_from(ChatMessageMediaAssetModel)
            .join(
                ChatMessage,
                cast(Any, ChatMessage.id) == cast(Any, ChatMessageMediaAssetModel.chat_message_id),
            )
            .where(cast(Any, ChatMessageMediaAssetModel.media_asset_id) == cast(Any, MediaAssetModel.id))
            .scalar_subquery()
        )
        where_clauses = self._build_owner_where_clauses(owner_user_id, status, purpose, referenced)
        order_by: list[Any]
        match sort:
            case "created_asc":
                order_by = [asc(cast(Any, MediaAssetModel.created_at)), asc(cast(Any, MediaAssetModel.id))]
            case "name_asc":
                order_by = [asc(cast(Any, MediaAssetModel.original_filename)), asc(cast(Any, MediaAssetModel.id))]
            case "size_desc":
                order_by = [desc(cast(Any, MediaAssetModel.source_size_bytes)), asc(cast(Any, MediaAssetModel.id))]
            case _:
                order_by = [desc(cast(Any, MediaAssetModel.created_at)), desc(cast(Any, MediaAssetModel.id))]
        statement = (
            select(
                MediaAssetModel.id,
                referenced_session_count.label("referenced_session_count"),
                referenced.label("referenced"),
            )
            .where(*where_clauses)
            .order_by(*order_by)
            .offset(offset)
            .limit(limit)
        )
        rows = (await self._session.execute(statement)).all()
        media_asset_ids = [media_asset_id for media_asset_id, _session_count, _is_referenced in rows]
        assets_by_id: dict[MediaAssetId, MediaAsset] = await self._get_many_by_id(owner_user_id, media_asset_ids)
        assets: list[tuple[MediaAsset, int, bool]] = []
        for media_asset_id, session_count, is_referenced in rows:
            asset = assets_by_id.get(media_asset_id)
            if asset is not None:
                assets.append((asset, int(session_count), bool(is_referenced)))
        return assets

    async def _get_many_by_id(
        self,
        owner_user_id: UserId,
        media_asset_ids: list[MediaAssetId],
    ) -> dict[MediaAssetId, MediaAsset]:
        if not media_asset_ids:
            return {}
        assets_result = await self._session.execute(
            select(MediaAssetModel).where(
                MediaAssetModel.owner_user_id == owner_user_id,
                cast(Any, MediaAssetModel.id).in_(media_asset_ids),
            )
        )
        db_assets = {db_asset.id: db_asset for db_asset in assets_result.scalars().all()}
        variants_result = await self._session.execute(
            select(MediaVariantModel).where(cast(Any, MediaVariantModel.media_asset_id).in_(media_asset_ids))
        )
        variants_by_asset_id: dict[MediaAssetId, list[MediaVariant]] = {}
        for item in variants_result.scalars().all():
            variants_by_asset_id.setdefault(item.media_asset_id, []).append(
                MediaVariant(
                    purpose=item.purpose,
                    kind=item.kind,
                    storage_key=MediaObjectKey.parse(item.storage_key),
                    content_type=item.content_type,
                    size_bytes=item.size_bytes,
                    image_properties=ImageProperties.model_validate(item.image_properties)
                    if item.image_properties
                    else None,
                    audio_properties=AudioProperties.model_validate(item.audio_properties)
                    if item.audio_properties
                    else None,
                )
            )
        return {
            media_asset_id: MediaAsset(
                id=db_asset.id,
                owner_user_id=db_asset.owner_user_id,
                source=db_asset.source,
                purpose=db_asset.purpose,
                processing_source=db_asset.processing_source,
                state=db_asset.state,
                original_filename=db_asset.original_filename,
                source_size_bytes=db_asset.source_size_bytes,
                created_at=db_asset.created_at,
                expires_at=db_asset.expires_at,
                variants=variants_by_asset_id.get(media_asset_id, []),
            )
            for media_asset_id, db_asset in db_assets.items()
        }

    async def get_summary_by_owner(
        self,
        owner_user_id: UserId,
        *,
        status: str | None = None,
        purpose: str | None = None,
    ) -> dict[str, int]:
        referenced = exists().where(
            cast(Any, ChatMessageMediaAssetModel.media_asset_id) == cast(Any, MediaAssetModel.id)
        )
        where_clauses = self._build_owner_where_clauses(owner_user_id, status, purpose, referenced)
        return await aggregate_media_summary(
            self._session,
            where_clauses=where_clauses,
            referenced=referenced,
        )

    async def find_existing_storage_keys(self, keys: list[MediaObjectKey]) -> set[MediaObjectKey]:
        if not keys:
            return set()
        statement = select(MediaVariantModel.storage_key).where(
            cast(Any, MediaVariantModel.storage_key).in_([k.to_wire_value() for k in keys])
        )
        result = await self._session.execute(statement)
        return {MediaObjectKey.parse(k) for k in result.scalars().all()}
