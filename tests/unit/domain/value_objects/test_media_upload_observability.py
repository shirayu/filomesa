"""Media upload observability contract tests."""

from filomesa.domain.errors.codes import (
    AuthErrorCode,
    ChatErrorCode,
    MediaErrorCode,
    ServerErrorCode,
    ValidationErrorCode,
)
from filomesa.domain.value_objects.media_upload_observability import (
    MediaUploadFailureCategory,
    classify_media_upload_failure,
)


def test_classify_media_upload_failure_covers_operational_categories() -> None:
    assert classify_media_upload_failure(AuthErrorCode.TOKEN_MISSING) is MediaUploadFailureCategory.AUTH
    assert (
        classify_media_upload_failure(ValidationErrorCode.REQUEST_VALIDATION) is MediaUploadFailureCategory.VALIDATION
    )
    assert (
        classify_media_upload_failure(MediaErrorCode.MEDIA_TRANSFORM_BUSY) is MediaUploadFailureCategory.TRANSFORM_BUSY
    )
    assert classify_media_upload_failure(MediaErrorCode.STORAGE_ERROR) is MediaUploadFailureCategory.STORAGE
    assert classify_media_upload_failure(MediaErrorCode.FILE_TOO_LARGE) is MediaUploadFailureCategory.VALIDATION
    assert classify_media_upload_failure(ServerErrorCode.INTERNAL_ERROR) is MediaUploadFailureCategory.INTERNAL
    assert classify_media_upload_failure(ChatErrorCode.GENERAL) is MediaUploadFailureCategory.INTERNAL
