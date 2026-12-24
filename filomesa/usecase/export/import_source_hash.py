"""Content-addressed hash for portable chat archives, for duplicate-import detection."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping

from filomesa.domain.value_objects.content_part import (
    ContentPart,
    DocumentPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
)
from filomesa.domain.value_objects.generation_record import GenerationResult
from filomesa.domain.value_objects.identifiers import ChatImportSourceHash, MediaAssetId
from filomesa.usecase.export.import_chat_archive import ArchivePayload, MediaImportSpec
from filomesa.usecase.export.portable_document import ChatPortableImportDocumentMessage

_MEDIA_PARTS = (ImagePart, InputAudioPart, OutputAudioPart, DocumentPart)


def media_content_digests(specs: list[MediaImportSpec]) -> dict[MediaAssetId, str]:
    """Map each media asset to a digest of its raw archived bytes."""
    return {spec.source_media_asset_id: hashlib.sha256(spec.data).hexdigest() for spec in specs}


def _canonical_part(part: ContentPart, media_digests: Mapping[MediaAssetId, str]) -> dict[str, object]:
    payload = part.model_dump(mode="json", exclude={"id"})
    if isinstance(part, _MEDIA_PARTS):
        payload.pop("media_asset_id", None)
        payload["media_content_digest"] = media_digests.get(part.media_asset_id)
    return payload


def _canonical_generation_result(result: GenerationResult | None) -> dict[str, object] | None:
    """Omit an absent failure so archives hashed before the field existed keep their hash.

    The failure source is server-assigned provenance rather than conversation content: importing
    rewrites it, so including it would hide a re-exported duplicate.
    """
    if result is None:
        return None
    payload: dict[str, object] = result.model_dump(mode="json", exclude={"failure"})
    if result.failure is not None:
        payload["failure"] = result.failure.model_dump(mode="json", exclude={"source"})
    return payload


def _canonical_message(
    message: ChatPortableImportDocumentMessage, media_digests: Mapping[MediaAssetId, str]
) -> dict[str, object]:
    return {
        "role": message.role.value,
        "parts": [_canonical_part(part, media_digests) for part in message.parts],
        "generation_request": message.generation_request.model_dump(mode="json")
        if message.generation_request
        else None,
        "generation_result": _canonical_generation_result(message.generation_result),
    }


def compute_import_source_hash(
    archive: ArchivePayload, media_digests: Mapping[MediaAssetId, str]
) -> ChatImportSourceHash:
    """Hash the normalized, order-preserving content of a portable chat document.

    Excludes volatile identity (session id, message ids, revision, timestamps,
    export metadata, and re-keyed media asset ids) so re-exporting and
    re-importing the same conversation content is detected as a duplicate.
    Media parts are compared by their raw byte content rather than by their
    per-export asset id.
    """
    canonical = {
        "title": archive.document.session.title,
        "messages": [_canonical_message(message, media_digests) for message in archive.document.messages],
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
