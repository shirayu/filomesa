"""Consistency checks between the import-only portable document schema and the
canonical export/response schemas it is derived from.

These tests are the independent oracle for the relaxation: they assert the
import schema's field set matches the canonical schemas field-for-field except
for the specific fields the import path is documented to relax, and that only
those fields became optional (nothing else silently drifted).
"""

from pydantic import BaseModel

from filomesa.domain.value_objects.content_part import ContentPart
from filomesa.presentation.schemas.export import (
    ChatPortableImportDocument,
    ChatPortableImportDocumentMessage,
    ChatPortableImportDocumentSession,
)
from filomesa.presentation.schemas.responses.chat import ChatMessageResponse, ChatSessionResponse

# Fields the import path is documented to relax (see export.py docstrings):
# the save path never sends/needs these, so they must be optional here and
# nowhere else should diverge from the canonical response schema.
_SESSION_RELAXED_FIELDS = {"created_at", "last_activity"}
_MESSAGE_RELAXED_FIELDS = {"created_at"}

# `parts` is intentionally excluded from the requiredness diff below: its element
# type differs by design (writable ContentPart, part id optional) rather than by
# requiredness, so it is checked separately.
_MESSAGE_FIELDS_WITH_DIFFERENT_ANNOTATION = {"parts"}


def _is_required(model: type[BaseModel], field_name: str) -> bool:
    return model.model_fields[field_name].is_required()


def test_import_session_field_set_matches_canonical_session_response() -> None:
    assert set(ChatPortableImportDocumentSession.model_fields) == set(ChatSessionResponse.model_fields)


def test_import_message_field_set_matches_canonical_message_response() -> None:
    assert set(ChatPortableImportDocumentMessage.model_fields) == set(ChatMessageResponse.model_fields)


def test_only_documented_session_fields_are_relaxed_to_optional() -> None:
    for field_name in ChatSessionResponse.model_fields:
        canonical_required = _is_required(ChatSessionResponse, field_name)
        import_required = _is_required(ChatPortableImportDocumentSession, field_name)

        if field_name in _SESSION_RELAXED_FIELDS:
            assert canonical_required, f"{field_name} is expected to be required upstream before relaxation"
            assert not import_required, f"{field_name} must be optional on the import document"
        else:
            assert import_required == canonical_required, (
                f"{field_name} requiredness drifted from the canonical session response"
            )


def test_only_documented_message_fields_are_relaxed_to_optional() -> None:
    for field_name in ChatMessageResponse.model_fields:
        if field_name in _MESSAGE_FIELDS_WITH_DIFFERENT_ANNOTATION:
            continue

        canonical_required = _is_required(ChatMessageResponse, field_name)
        import_required = _is_required(ChatPortableImportDocumentMessage, field_name)

        if field_name in _MESSAGE_RELAXED_FIELDS:
            assert canonical_required, f"{field_name} is expected to be required upstream before relaxation"
            assert not import_required, f"{field_name} must be optional on the import document"
        else:
            assert import_required == canonical_required, (
                f"{field_name} requiredness drifted from the canonical message response"
            )


def test_import_message_parts_use_the_writable_domain_content_part() -> None:
    """parts uses the writable domain ContentPart (id optional, legacy keys tolerated).

    Archive imports re-map parsed parts through the import use case and never read
    part id back, so response-shaped parts (id mandatory) would reject legitimate
    files that omit it. Unlike the save request, the document must also parse
    DocumentPart and metadata keys the importer reads from the raw payload, so it
    intentionally does not share SaveChatMessageRequest's closed save-part union.
    """
    assert ChatPortableImportDocumentMessage.model_fields["parts"].annotation == list[ContentPart]


def test_workflow_execution_history_is_optional_on_import_document() -> None:
    field = ChatPortableImportDocument.model_fields["workflow_execution_history"]
    assert not field.is_required()
    assert field.default is None
