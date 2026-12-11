"""Media representation selection policy."""

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.media_asset import (
    MediaPurpose,
    MediaRepresentation,
    MediaVariantKind,
)

_VISION_SELECTION_ORDER: dict[MediaRepresentation, tuple[MediaVariantKind, ...]] = {
    MediaRepresentation.PREVIEW: (
        MediaVariantKind.THUMBNAIL,
        MediaVariantKind.RESIZED,
        MediaVariantKind.ORIGINAL,
    ),
    MediaRepresentation.DISPLAY: (
        MediaVariantKind.RESIZED,
        MediaVariantKind.ORIGINAL,
    ),
    MediaRepresentation.FULL: (MediaVariantKind.ORIGINAL,),
    MediaRepresentation.DOWNLOAD: (MediaVariantKind.ORIGINAL,),
}


def select_media_variant(asset: MediaAsset, representation: MediaRepresentation) -> MediaVariant:
    """Select a registered variant for a public representation."""
    if asset.purpose is MediaPurpose.VISION:
        order = _VISION_SELECTION_ORDER[representation]
    elif asset.purpose is MediaPurpose.AUDIO:
        if representation not in {
            MediaRepresentation.DISPLAY,
            MediaRepresentation.FULL,
            MediaRepresentation.DOWNLOAD,
        }:
            raise AppException(MediaErrorCode.INVALID_PURPOSE, "Representation is not supported for this media purpose")
        order = (MediaVariantKind.ORIGINAL,)
    else:
        raise AppException(MediaErrorCode.INVALID_PURPOSE, "Representation is not supported for this media purpose")

    variants = {variant.kind: variant for variant in asset.variants}
    for kind in order:
        variant = variants.get(kind)
        if variant is not None:
            return variant
    raise AppException(MediaErrorCode.MEDIA_INTEGRITY_ERROR, "Required media variant is missing")
