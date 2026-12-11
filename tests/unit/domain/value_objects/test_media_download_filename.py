"""Tests for media download filename derivation."""

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.media_asset import (
    _normalize_original_filename,
    _validate_content_type,
    derive_download_filename,
)


@pytest.mark.parametrize(
    ("original_filename", "content_type", "expected"),
    [
        ("photo.jpg", "image/avif", "photo.avif"),
        ("photo.png", "image/webp", "photo.webp"),
        ("photo.png", "image/jpeg", "photo.jpg"),
        ("recording.wav", "audio/mpeg", "recording.mp3"),
        (None, "application/pdf", "download.pdf"),
    ],
)
def test_derive_download_filename_uses_delivered_content_type(
    original_filename: str | None,
    content_type: str,
    expected: str,
) -> None:
    assert derive_download_filename(original_filename, content_type) == expected


def test_derive_download_filename_falls_back_to_registered_mime_extension() -> None:
    assert derive_download_filename("archive.data", "application/json") == "archive.json"


def test_derive_download_filename_keeps_no_extension_for_unknown_mime() -> None:
    assert derive_download_filename("archive.data", "application/x-unknown-media") == "archive"


def test_normalize_original_filename_validation() -> None:
    # 2. Non-str input raises exception
    with pytest.raises(AppException) as exc_info:
        _normalize_original_filename(123)
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    # 3. Empty string, ., .. basename raises exception
    for val in ("", ".", "..", "dir/", "dir/.", "dir/.."):
        with pytest.raises(AppException) as exc_info:
            _normalize_original_filename(val)
        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    # 4. Over 255 bytes raises exception
    long_name = "a" * 256
    with pytest.raises(AppException) as exc_info:
        _normalize_original_filename(long_name)
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    # 5. Control characters raise exception
    with pytest.raises(AppException) as exc_info:
        _normalize_original_filename("test\nfile.jpg")
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    with pytest.raises(AppException) as exc_info:
        _normalize_original_filename("test\x7ffile.jpg")
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    # Normal case
    assert _normalize_original_filename("C:\\path\\to\\file.jpg") == "file.jpg"


def test_validate_content_type_validation() -> None:
    # 6. Invalid chars or no '/' raises exception
    with pytest.raises(AppException) as exc_info:
        _validate_content_type("")
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    with pytest.raises(AppException) as exc_info:
        _validate_content_type("imagejpeg")
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    with pytest.raises(AppException) as exc_info:
        _validate_content_type("image/jpeg\n")
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    # Normal case
    assert _validate_content_type("image/jpeg") == "image/jpeg"
