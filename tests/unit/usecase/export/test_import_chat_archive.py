"""Tests for portable ZIP archive parsing and media reference extraction."""

from __future__ import annotations

import io
import json
import stat
import uuid
import zipfile

import pytest

import filomesa.usecase.export.import_chat_archive as archive_module
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import ContentPartType, DocumentPart, ImagePart, OutputAudioPart
from filomesa.domain.value_objects.media_asset import MediaPurpose
from filomesa.usecase.export.import_chat_archive import ArchivePayload, MediaImportSpec, media_specs, read_archive
from tests.unit.usecase.export.test_import_chat_with_media import SOURCE_MEMBER_BYTES, _archive_payload


def _zip_members(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def test_archive_reader_rejects_bad_zip_and_invalid_chat_payload() -> None:
    with pytest.raises(AppException) as bad_zip:
        read_archive(b"not-a-zip")
    assert bad_zip.value.error_code is ChatErrorCode.IMPORT_INVALID_FORMAT

    with pytest.raises(AppException) as invalid_json:
        read_archive(_zip_members({"chat.json": b"not-json"}))
    assert invalid_json.value.error_code is ChatErrorCode.IMPORT_PARSE_ERROR


def test_archive_reader_requires_exactly_one_chat_document() -> None:
    for members in ({"media/file": b"data"}, {"chat.json": b"{}", "chat.toml": b"title='x'"}):
        with pytest.raises(AppException, match="exactly one"):
            read_archive(_zip_members(members))


def test_archive_reader_rejects_unsafe_and_duplicate_members() -> None:
    for name in ("../chat.json", "media\\chat.json"):
        with pytest.raises(AppException, match="invalid|traversal"):
            read_archive(_zip_members({name: b"{}"}))

    duplicate = io.BytesIO()
    with zipfile.ZipFile(duplicate, "w") as archive:
        archive.writestr("chat.json", b"{}")
        with pytest.warns(UserWarning, match="Duplicate name"):
            archive.writestr("chat.json", b"{}")
    with pytest.raises(AppException, match="duplicate"):
        read_archive(duplicate.getvalue())


def test_archive_reader_ignores_directories_and_rejects_symlinks() -> None:
    directory_archive = _zip_members({"media/": b"", "chat.json": b"{}"})
    with pytest.raises(AppException, match="contract"):
        read_archive(directory_archive)

    symlink = zipfile.ZipInfo("chat.json")
    symlink.external_attr = stat.S_IFLNK << 16
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(symlink, b"{}")
    with pytest.raises(AppException, match="symbolic link"):
        read_archive(buffer.getvalue())


def test_archive_payload_helpers_cover_json_toml_and_validation_failures() -> None:
    assert archive_module._parse_chat_payload("chat.toml", b"title = 'portable'") == {"title": "portable"}
    with pytest.raises(AppException, match="Unable to parse"):
        archive_module._parse_chat_payload("chat.toml", b"title = [")
    with pytest.raises(AppException, match="Invalid document"):
        archive_module._as_mapping([], context="document")

    archive_data, _, _ = _archive_payload(uuid.uuid4())
    parsed = read_archive(archive_data)
    raw_document = json.loads(json.dumps(parsed.raw_document))
    invalid_raw = ArchivePayload(document=parsed.document, raw_document={"messages": "bad"}, files=parsed.files)
    with pytest.raises(AppException, match="message payload"):
        media_specs(invalid_raw)

    inconsistent_messages = dict(raw_document)
    inconsistent_messages["messages"] = []
    with pytest.raises(AppException, match="inconsistent"):
        media_specs(ArchivePayload(document=parsed.document, raw_document=inconsistent_messages, files=parsed.files))

    invalid_parts = json.loads(json.dumps(parsed.raw_document))
    invalid_parts["messages"][0]["parts"] = "bad"
    with pytest.raises(AppException, match="parts are invalid"):
        media_specs(ArchivePayload(document=parsed.document, raw_document=invalid_parts, files=parsed.files))

    inconsistent_parts = json.loads(json.dumps(parsed.raw_document))
    inconsistent_parts["messages"][0]["parts"] = []
    with pytest.raises(AppException, match="parts are inconsistent"):
        media_specs(ArchivePayload(document=parsed.document, raw_document=inconsistent_parts, files=parsed.files))


@pytest.mark.parametrize("field", ["user_id", "session_id"])
def test_validate_ownership_rejects_foreign_message_scope(field: str) -> None:
    archive_data, _, _ = _archive_payload(uuid.uuid4())
    parsed = read_archive(archive_data)
    user_id = parsed.document.session.user_id
    message = parsed.document.messages[0].model_copy(update={field: uuid.uuid4()})
    document = parsed.document.model_copy(update={"messages": [message]})

    with pytest.raises(AppException) as exc_info:
        archive_module.validate_ownership(document, user_id)
    assert exc_info.value.error_code is ChatErrorCode.IMPORT_PARSE_ERROR
    assert exc_info.value.message == "Portable chat document does not match the import contract"


def test_media_specs_require_export_relative_path_without_filename_fallback() -> None:
    archive_data, _, _ = _archive_payload(uuid.uuid4())
    parsed = read_archive(archive_data)
    raw_document = json.loads(json.dumps(parsed.raw_document))
    raw_part: dict[str, object] = raw_document["messages"][0]["parts"][1]
    assert raw_part["filename"] == "photo.png"
    raw_part.pop("export_relative_path")
    document = ArchivePayload(document=parsed.document, raw_document=raw_document, files=parsed.files)

    with pytest.raises(AppException, match="missing export_relative_path"):
        media_specs(document)


def test_media_specs_reject_missing_media_member() -> None:
    archive_data, _, _ = _archive_payload(uuid.uuid4())
    parsed = read_archive(archive_data)

    with pytest.raises(AppException, match="missing media member"):
        media_specs(
            ArchivePayload(document=parsed.document, raw_document=parsed.raw_document, files={"chat.json": b""})
        )


@pytest.mark.parametrize(
    ("part_metadata", "expected_filename"),
    [
        ({"filename": "a.jpeg", "original_size_bytes": 999_999}, "a.jpeg"),
        ({"filename": None, "original_size_bytes": None}, None),
        ({}, None),
    ],
)
@pytest.mark.parametrize("archive_format", ["json", "toml"])
def test_media_specs_take_the_filename_from_the_document_including_null_and_absent(
    part_metadata: dict[str, object], expected_filename: str | None, archive_format: str
) -> None:
    archive_data, source_media_id, _ = _archive_payload(
        uuid.uuid4(), part_metadata=part_metadata, archive_format=archive_format
    )
    parsed = read_archive(archive_data)

    specs, _ = media_specs(parsed)

    assert [(spec.source_media_asset_id, spec.original_filename) for spec in specs] == [
        (source_media_id, expected_filename)
    ]
    assert specs[0].data == SOURCE_MEMBER_BYTES


@pytest.mark.parametrize("filename", ["", "bad\x00name.png", "x" * 300])
def test_media_spec_rejects_an_invalid_non_null_filename_as_an_import_error(filename: str) -> None:
    archive_data, _, _ = _archive_payload(uuid.uuid4(), part_metadata={"filename": filename})
    parsed = read_archive(archive_data)

    with pytest.raises(AppException) as exc_info:
        media_specs(parsed)

    assert exc_info.value.error_code is ChatErrorCode.IMPORT_PARSE_ERROR
    assert "invalid filename" in (exc_info.value.message or "")


def test_media_spec_for_output_audio_keeps_the_path_derived_filename() -> None:
    media_id = uuid.uuid4()
    part = OutputAudioPart(type=ContentPartType.OUTPUT_AUDIO, media_asset_id=media_id, media_type="audio/mpeg")
    path = f"media/{media_id}_reply.mp3"

    spec = archive_module._build_media_import_spec(part, {"export_relative_path": path}, {path: b"audio"})

    assert spec is not None
    assert spec.original_filename == "reply.mp3"
    assert spec.purpose is MediaPurpose.AUDIO


def test_media_spec_for_output_audio_rejects_an_invalid_path_derived_filename() -> None:
    media_id = uuid.uuid4()
    part = OutputAudioPart(type=ContentPartType.OUTPUT_AUDIO, media_asset_id=media_id, media_type="audio/mpeg")
    path = f"media/{media_id}_{'a' * 300}.mp3"

    with pytest.raises(AppException) as exc_info:
        archive_module._build_media_import_spec(part, {"export_relative_path": path}, {path: b"audio"})

    assert exc_info.value.error_code is ChatErrorCode.IMPORT_PARSE_ERROR
    assert "invalid filename" in (exc_info.value.message or "")


def test_media_spec_registration_rejects_conflicting_metadata() -> None:
    media_id = uuid.uuid4()
    first = MediaImportSpec(
        source_media_asset_id=media_id,
        relative_path="media/a.png",
        data=b"a",
        content_type="image/png",
        original_filename="a.png",
        purpose=MediaPurpose.VISION,
    )
    second = first.model_copy(update={"content_type": "image/jpeg"})
    with pytest.raises(AppException, match="conflicting metadata"):
        archive_module._register_media_spec({media_id: first}, second)


def test_member_path_validation_requires_matching_asset_prefix() -> None:
    archive_data, _, _ = _archive_payload(uuid.uuid4())
    parsed = read_archive(archive_data)
    part = parsed.document.messages[0].parts[1]
    assert isinstance(part, ImagePart)
    with pytest.raises(AppException, match="does not match"):
        archive_module._member_path_for_part(part=part, raw_part={"export_relative_path": "media/wrong.png"})
    with pytest.raises(AppException, match="missing export_relative_path"):
        archive_module._member_path_for_part(part=part, raw_part={"filename": "photo.png"})


def test_archive_member_reader_maps_read_failures_and_expansion() -> None:
    info = zipfile.ZipInfo("chat.json")

    class _BrokenArchive:
        def open(self, _info: zipfile.ZipInfo) -> object:
            raise KeyError("member")

    with pytest.raises(AppException, match="Unable to read ZIP member"):
        archive_module._read_archive_member_data(_BrokenArchive(), info, 10)  # pyright: ignore[reportArgumentType]  # fake archive exercises ZIP error mapping

    class _Member:
        def __enter__(self) -> _Member:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self, _size: int) -> bytes:
            return b"12"

    class _Archive:
        def open(self, _info: zipfile.ZipInfo) -> _Member:
            return _Member()

    archive = _Archive()
    with pytest.raises(AppException, match="expands"):
        archive_module._read_archive_member_data(archive, info, 1)  # pyright: ignore[reportArgumentType]  # fake archive exercises size enforcement


def test_media_specs_skips_duplicate_document_references() -> None:
    archive_data, _, document_id = _archive_payload(uuid.uuid4(), include_document=True)
    parsed = read_archive(archive_data)
    message = parsed.document.messages[0]
    document_part = next(part for part in message.parts if isinstance(part, DocumentPart))
    updated_message = message.model_copy(update={"parts": [*message.parts, document_part]})
    raw_document = json.loads(json.dumps(parsed.raw_document))
    raw_document["messages"][0]["parts"].append(raw_document["messages"][0]["parts"][2])
    updated = ArchivePayload(
        document=parsed.document.model_copy(update={"messages": [updated_message]}),
        raw_document=raw_document,
        files=parsed.files,
    )

    _, skipped = media_specs(updated)
    assert skipped == [document_id]
