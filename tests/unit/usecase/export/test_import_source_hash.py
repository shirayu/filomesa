"""Stability of the portable archive hash across the generation failure contract."""

import hashlib

from filomesa.usecase.export.import_chat_archive import ArchivePayload
from filomesa.usecase.export.import_source_hash import compute_import_source_hash
from filomesa.usecase.export.portable_document import ChatPortableImportDocument

SESSION_ID = "00000000-0000-0000-0000-000000000001"
USER_ID = "00000000-0000-0000-0000-000000000002"
MESSAGE_ID = "00000000-0000-0000-0000-000000000003"


def _archive(generation_result: dict[str, object]) -> ArchivePayload:
    document = ChatPortableImportDocument.model_validate(
        {
            "export_info": {"exported_at": "2026-01-01T00:00:00Z"},
            "session": {"id": SESSION_ID, "user_id": USER_ID, "title": "t", "revision": 1},
            "messages": [
                {
                    "id": MESSAGE_ID,
                    "role": "assistant",
                    "parts": [{"type": "text", "text": "hi"}],
                    "generation_result": generation_result,
                }
            ],
        }
    )
    return ArchivePayload(document=document, raw_document={}, files={})


def test_hash_of_an_archive_without_failure_is_unchanged_from_before_the_field_existed() -> None:
    # Canonical text as produced before GenerationResult gained ``failure``; written out, not recomputed.
    canonical = (
        '{"messages":[{"generation_request":null,"generation_result":{"finish_reason":"stop","token_usage":null},'
        '"parts":[{"text":"hi","type":"text"}],"role":"assistant"}],"title":"t"}'
    )

    assert (
        compute_import_source_hash(_archive({"finish_reason": "stop"}), {})
        == hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    )


def test_failure_changes_the_hash_but_its_server_assigned_source_does_not() -> None:
    code = "error.externalApi.openaiError"
    observed = compute_import_source_hash(_archive({"failure": {"source": "server_observed", "error_code": code}}), {})
    reported = compute_import_source_hash(_archive({"failure": {"source": "client_reported", "error_code": code}}), {})
    succeeded = compute_import_source_hash(_archive({}), {})

    assert observed == reported
    assert observed != succeeded
