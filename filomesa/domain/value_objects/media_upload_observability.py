"""Media upload observability contracts."""

from __future__ import annotations

from enum import StrEnum

from filomesa.domain.errors.codes import AuthErrorCode, ErrorCode, MediaErrorCode, ServerErrorCode, ValidationErrorCode


class MediaUploadFailureCategory(StrEnum):
    """Operational categories for media upload failures."""

    AUTH = "auth"
    INTERNAL = "internal"
    NETWORK = "network"
    STORAGE = "storage"
    TRANSFORM_BUSY = "transform_busy"
    VALIDATION = "validation"


def classify_media_upload_failure(error_code: ErrorCode) -> MediaUploadFailureCategory:
    """Classify an upload AppException for operational logging."""
    if isinstance(error_code, AuthErrorCode):
        return MediaUploadFailureCategory.AUTH
    if isinstance(error_code, ValidationErrorCode):
        return MediaUploadFailureCategory.VALIDATION
    if error_code is MediaErrorCode.MEDIA_TRANSFORM_BUSY:
        return MediaUploadFailureCategory.TRANSFORM_BUSY
    if error_code is MediaErrorCode.STORAGE_ERROR:
        return MediaUploadFailureCategory.STORAGE
    if isinstance(error_code, MediaErrorCode):
        return MediaUploadFailureCategory.VALIDATION
    if isinstance(error_code, ServerErrorCode):
        return MediaUploadFailureCategory.INTERNAL
    return MediaUploadFailureCategory.INTERNAL


__all__ = ["MediaUploadFailureCategory", "classify_media_upload_failure"]
