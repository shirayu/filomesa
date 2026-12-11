"""Portable import preservation for generation context provenance."""

import uuid

from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.generation_record import (
    GenerationContextSelection,
    GenerationRequestSnapshot,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.schemas.export import ChatPortableImportDocumentMessage
from filomesa.usecase.export.import_chat_with_media import build_imported_domain_messages


def test_portable_import_preserves_generation_context_selection() -> None:
    expected = GenerationContextSelection(
        message_ids=[uuid.UUID("00000000-0000-0000-0000-000000000001")],
    )
    source = ChatPortableImportDocumentMessage(
        id=uuid.uuid4(),
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="answer")],
        session_id=None,
        user_id=None,
        parent_chat_message_id=None,
        generation_request=GenerationRequestSnapshot(context_selection=expected),
    )

    imported = build_imported_domain_messages([source], {}, {})

    assert imported[0].generation_request is not None
    assert imported[0].generation_request.context_selection == expected
