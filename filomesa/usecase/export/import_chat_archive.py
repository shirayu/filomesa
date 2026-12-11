"""Archive parsing and media reference extraction for ZIP chat imports."""

from __future__ import annotations

import io
import json
import stat
import tomllib
import zipfile
from collections.abc import Mapping
from pathlib import PurePosixPath

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from filomesa.domain.constants import ExportSettingsDefaults
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import (
    ContentPart,
    DocumentPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
)
from filomesa.domain.value_objects.identifiers import ByteSize, MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import MediaPurpose, OriginalFilename
from filomesa.usecase.export.portable_document import ChatPortableImportDocument

_OBJECT_MAPPING_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])
_OBJECT_LIST_ADAPTER: TypeAdapter[list[object]] = TypeAdapter(list[object])
_ORIGINAL_FILENAME_ADAPTER: TypeAdapter[OriginalFilename] = TypeAdapter(OriginalFilename)
_MEDIA_ARCHIVE_DIR = "media"
_SUPPORTED_MEDIA_PARTS = (ImagePart, InputAudioPart, OutputAudioPart)


class MediaImportSpec(BaseModel):
    """Validated source information for one media asset in an archive."""

    model_config = ConfigDict(frozen=True)

    source_media_asset_id: MediaAssetId
    relative_path: str
    data: bytes
    content_type: str
    original_filename: OriginalFilename | None
    purpose: MediaPurpose


class ArchivePayload(BaseModel):
    """Parsed archive payload kept inside the use-case boundary."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    document: ChatPortableImportDocument
    raw_document: object
    files: dict[str, bytes]


class ArchiveLimits(BaseModel):
    """Resource limits applied while reading an uploaded chat archive."""

    model_config = ConfigDict(frozen=True)

    max_archive_bytes: ByteSize = Field(default=ExportSettingsDefaults.ZIP_IMPORT_MAX_ARCHIVE_BYTES, gt=0)
    max_uncompressed_bytes: ByteSize = Field(
        default=ExportSettingsDefaults.ZIP_IMPORT_MAX_UNCOMPRESSED_BYTES,
        gt=0,
    )
    max_members: int = Field(default=ExportSettingsDefaults.ZIP_IMPORT_MAX_MEMBERS, gt=0)


def import_error(message: str, *, invalid_format: bool = False) -> AppException:
    code = ChatErrorCode.IMPORT_INVALID_FORMAT if invalid_format else ChatErrorCode.IMPORT_PARSE_ERROR
    return AppException(code, message)


def import_size_error(message: str) -> AppException:
    """Build the canonical error for an archive resource limit violation."""
    return AppException(ChatErrorCode.IMPORT_FILE_TOO_LARGE, message)


def _as_mapping(value: object, *, context: str) -> dict[str, object]:
    try:
        return _OBJECT_MAPPING_ADAPTER.validate_python(value)
    except ValidationError as exc:
        raise import_error(f"Invalid {context} in portable chat document") from exc


def _safe_archive_member_name(name: str) -> str:
    if not name or "\\" in name:
        raise import_error("ZIP contains an invalid member path", invalid_format=True)
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        raise import_error("ZIP contains a path traversal member", invalid_format=True)
    return path.as_posix()


def _parse_chat_payload(filename: str, data: bytes) -> object:
    try:
        text = data.decode("utf-8")
        if filename == "chat.json":
            return json.loads(text)
        return tomllib.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError, tomllib.TOMLDecodeError, ValueError) as exc:
        raise import_error(f"Unable to parse {filename}") from exc


def _read_archive_member_data(
    archive: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    remaining_bytes: int,
) -> bytes:
    try:
        with archive.open(info) as member:
            data = member.read(remaining_bytes + 1)
    except (KeyError, RuntimeError, ValueError, zipfile.BadZipFile) as exc:
        raise import_error("Unable to read ZIP member") from exc
    if len(data) > remaining_bytes:
        raise import_size_error("The uploaded ZIP archive expands beyond the size limit")
    return data


def _read_archive_member(
    archive: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    limits: ArchiveLimits,
    files: Mapping[str, bytes],
    uncompressed_bytes: int,
) -> tuple[str, bytes] | None:
    name = _safe_archive_member_name(info.filename)
    if info.is_dir():
        return None
    if stat.S_ISLNK(info.external_attr >> 16):
        raise import_error("ZIP contains a symbolic link", invalid_format=True)
    if name in files:
        raise import_error("ZIP contains duplicate member names", invalid_format=True)
    remaining_bytes = limits.max_uncompressed_bytes - uncompressed_bytes
    if info.file_size > remaining_bytes:
        raise import_size_error("The uploaded ZIP archive expands beyond the size limit")
    return name, _read_archive_member_data(archive, info, remaining_bytes)


def _read_archive_files(archive: zipfile.ZipFile, limits: ArchiveLimits) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    uncompressed_bytes = 0
    for member_count, info in enumerate(archive.infolist(), start=1):
        if member_count > limits.max_members:
            raise import_size_error("The uploaded ZIP archive contains too many members")
        member = _read_archive_member(archive, info, limits, files, uncompressed_bytes)
        if member is None:
            continue
        name, data = member
        files[name] = data
        uncompressed_bytes += len(data)
    return files


def read_archive(zip_data: bytes, limits: ArchiveLimits | None = None) -> ArchivePayload:
    limits = limits or ArchiveLimits()
    if not zip_data:
        raise import_error("The uploaded ZIP archive is empty", invalid_format=True)
    if len(zip_data) > limits.max_archive_bytes:
        raise import_size_error("The uploaded ZIP archive exceeds the size limit")

    try:
        with zipfile.ZipFile(io.BytesIO(zip_data)) as archive:
            files = _read_archive_files(archive, limits)
    except zipfile.BadZipFile as exc:
        raise import_error("The uploaded file is not a valid ZIP archive", invalid_format=True) from exc

    chat_filenames = [name for name in files if name in {"chat.json", "chat.toml"}]
    if len(chat_filenames) != 1:
        raise import_error("ZIP must contain exactly one chat.json or chat.toml file", invalid_format=True)

    filename = chat_filenames[0]
    raw_document = _parse_chat_payload(filename, files[filename])
    try:
        document = ChatPortableImportDocument.model_validate(raw_document)
    except ValidationError as exc:
        raise import_error("Portable chat document does not match the import contract") from exc
    return ArchivePayload(document=document, raw_document=raw_document, files=files)


def validate_ownership(document: ChatPortableImportDocument, user_id: UserId) -> None:
    """Reject archive IDs that do not belong to the importer as an input contract violation."""
    mismatch = import_error("Portable chat document does not match the import contract")
    if document.session.user_id != user_id:
        raise mismatch
    for message in document.messages:
        if message.user_id is not None and message.user_id != user_id:
            raise mismatch
        if message.session_id is not None and message.session_id != document.session.id:
            raise mismatch


def _raw_message_parts(raw_document: object, message_count: int) -> list[list[dict[str, object]]]:
    payload = _as_mapping(raw_document, context="document")
    try:
        raw_messages = _OBJECT_LIST_ADAPTER.validate_python(payload.get("messages"))
    except ValidationError as exc:
        raise import_error("Portable message payload is invalid") from exc
    if len(raw_messages) != message_count:
        raise import_error("Portable message payload is inconsistent")
    result: list[list[dict[str, object]]] = []
    for raw_message in raw_messages:
        message_mapping = _as_mapping(raw_message, context="message")
        try:
            raw_parts = _OBJECT_LIST_ADAPTER.validate_python(message_mapping.get("parts"))
        except ValidationError as exc:
            raise import_error("Portable message parts are invalid") from exc
        result.append([_as_mapping(raw_part, context="part") for raw_part in raw_parts])
    return result


class ArchivePartMetadata(BaseModel):
    """Document-owned metadata of one archived media part, read from the raw part payload.

    Domain reference parts no longer carry the filename, so the import reads it here.
    The document's size claim is informational and intentionally not modeled.
    """

    model_config = ConfigDict(extra="ignore", frozen=True)

    filename: OriginalFilename | None = None


def _archive_part_metadata(raw_part: Mapping[str, object]) -> ArchivePartMetadata:
    try:
        return ArchivePartMetadata.model_validate(raw_part)
    except (ValidationError, AppException) as exc:
        raise import_error("Media part has an invalid filename") from exc


def _member_path_for_part(
    *,
    part: ImagePart | InputAudioPart | OutputAudioPart,
    raw_part: Mapping[str, object],
) -> str:
    raw_path = raw_part.get("export_relative_path")
    if not isinstance(raw_path, str) or not raw_path:
        raise import_error("Media part is missing export_relative_path")
    path = _safe_archive_member_name(raw_path)
    prefix = f"{_MEDIA_ARCHIVE_DIR}/{part.media_asset_id}_"
    if not path.startswith(prefix) or path == prefix or "/" in path.removeprefix(prefix):
        raise import_error("Media part export_relative_path does not match its asset ID")
    return path


def _output_audio_filename(relative_path: str) -> OriginalFilename:
    """OutputAudioPart keeps its path-derived name; its ownership is outside the metadata removal."""
    try:
        return _ORIGINAL_FILENAME_ADAPTER.validate_python(PurePosixPath(relative_path).name.split("_", 1)[1])
    except (ValidationError, AppException) as exc:
        raise import_error("Media part has an invalid filename") from exc


def _build_media_import_spec(
    part: ContentPart,
    raw_part: Mapping[str, object],
    files: Mapping[str, bytes],
) -> MediaImportSpec | None:
    if not isinstance(part, _SUPPORTED_MEDIA_PARTS):
        return None
    relative_path = _member_path_for_part(part=part, raw_part=raw_part)
    data = files.get(relative_path)
    if data is None:
        raise import_error(f"ZIP is missing media member {relative_path}")
    if isinstance(part, OutputAudioPart):
        original_filename = _output_audio_filename(relative_path)
    else:
        original_filename = _archive_part_metadata(raw_part).filename
    purpose = MediaPurpose.VISION if isinstance(part, ImagePart) else MediaPurpose.AUDIO
    return MediaImportSpec(
        source_media_asset_id=part.media_asset_id,
        relative_path=relative_path,
        data=data,
        content_type=part.media_type,
        original_filename=original_filename,
        purpose=purpose,
    )


def _register_media_spec(specs_by_id: dict[MediaAssetId, MediaImportSpec], spec: MediaImportSpec) -> None:
    previous = specs_by_id.get(spec.source_media_asset_id)
    if previous is not None and (
        previous.relative_path != spec.relative_path
        or previous.content_type != spec.content_type
        or previous.purpose != spec.purpose
    ):
        raise import_error("One media asset is referenced with conflicting metadata")
    specs_by_id.setdefault(spec.source_media_asset_id, spec)


def media_specs(archive: ArchivePayload) -> tuple[list[MediaImportSpec], list[MediaAssetId]]:
    raw_parts_by_message = _raw_message_parts(archive.raw_document, len(archive.document.messages))
    specs_by_id: dict[MediaAssetId, MediaImportSpec] = {}
    skipped: list[MediaAssetId] = []

    for message_index, message in enumerate(archive.document.messages):
        raw_parts = raw_parts_by_message[message_index]
        if len(raw_parts) != len(message.parts):
            raise import_error("Portable message parts are inconsistent")
        for part_index, part in enumerate(message.parts):
            raw_part = raw_parts[part_index]
            if isinstance(part, DocumentPart):
                if part.media_asset_id not in skipped:
                    skipped.append(part.media_asset_id)
                continue
            spec = _build_media_import_spec(part, raw_part, archive.files)
            if spec is not None:
                _register_media_spec(specs_by_id, spec)

    return list(specs_by_id.values()), skipped
