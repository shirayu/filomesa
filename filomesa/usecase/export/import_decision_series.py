"""Decision series acceptance for portable chat documents."""

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.services.decision_series_policy import validate_decision_series
from filomesa.usecase.common.chat import validate_parent_relationships
from filomesa.usecase.export.portable_document import ChatPortableImportDocument


def validate_document_decision_series(document: ChatPortableImportDocument) -> None:
    """Reject invalid parent graphs and Decision series before any storage or database write."""
    messages = [
        ChatMessage(
            id=message.id,
            role=message.role,
            parts=message.parts,
            parent_chat_message_id=message.parent_chat_message_id,
        )
        for message in document.messages
    ]
    validate_parent_relationships(messages)
    validate_decision_series(messages)
