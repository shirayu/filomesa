"""Media inventory response mapping."""

from filomesa.domain.value_objects.media_asset import MediaPurpose, MediaRepresentation
from filomesa.presentation.media_urls import media_content_url
from filomesa.presentation.schemas.responses.media import (
    MediaListResponse,
    MediaListSummary,
    MediaReferenceResponseItem,
    MediaReferencesResponse,
    MediaResponseItem,
    MediaVariantResponseItem,
)
from filomesa.usecase.media.get_media_references import GetMediaReferencesUseCaseResponse
from filomesa.usecase.media.inventory_models import ListUserMediaUseCaseResponse


def build_media_list_response(result: ListUserMediaUseCaseResponse) -> MediaListResponse:
    response_items = [
        MediaResponseItem(
            media_asset_id=item.media_asset_id,
            status=item.status,
            state=item.state,
            purpose=item.purpose,
            display_name=item.display_name,
            original_filename=item.original_filename,
            source_size_bytes=item.source_size_bytes,
            original_variant_size_bytes=item.original_variant_size_bytes,
            stored_size_bytes=item.stored_size_bytes,
            created_at=item.created_at,
            content_type=item.content_type,
            expires_at=item.expires_at,
            preview_url=(
                media_content_url(item.media_asset_id, MediaRepresentation.PREVIEW)
                if item.purpose == MediaPurpose.VISION
                else None
            ),
            download_url=media_content_url(item.media_asset_id, MediaRepresentation.DOWNLOAD),
            referenced_session_count=item.referenced_session_count,
            image_properties=item.image_properties,
            audio_properties=item.audio_properties,
            variants=[
                MediaVariantResponseItem(
                    kind=v.kind,
                    content_type=v.content_type,
                    size_bytes=v.size_bytes,
                    image_properties=v.image_properties,
                    audio_properties=v.audio_properties,
                )
                for v in item.variants
            ],
        )
        for item in result.items
    ]
    summary = MediaListSummary(
        total_source_size_bytes=result.summary.total_source_size_bytes,
        total_original_variant_size_bytes=result.summary.total_original_variant_size_bytes,
        total_stored_size_bytes=result.summary.total_stored_size_bytes,
        total_variants_count=result.summary.total_variants_count,
        temporary_count=result.summary.temporary_count,
        in_use_count=result.summary.in_use_count,
        unreferenced_count=result.summary.unreferenced_count,
        vision_count=result.summary.vision_count,
        audio_count=result.summary.audio_count,
        document_count=result.summary.document_count,
    )
    return MediaListResponse(items=response_items, next_cursor=result.next_cursor, summary=summary)


def build_media_references_response(result: GetMediaReferencesUseCaseResponse) -> MediaReferencesResponse:
    return MediaReferencesResponse(
        items=[
            MediaReferenceResponseItem(
                session_id=item.session_id,
                session_title=item.session_title,
                message_id=item.message_id,
                message_role=item.message_role,
                created_at=item.created_at,
            )
            for item in result.items
        ]
    )
