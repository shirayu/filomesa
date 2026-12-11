"""Pydantic contract models for portable chat documents."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from filomesa.domain.value_objects.chat_session import ChatSessionMetadata
from filomesa.domain.value_objects.content_part import ContentPart
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision, UserId
from filomesa.domain.value_objects.message_role import MessageRole


class ExportFormatVersion(StrEnum):
    """Supported export format versions."""

    V2_0 = "2.0"
    V3_0 = "3.0"
    V4_0 = "4.0"
    V5_0 = "5.0"


class ExportInfo(BaseModel):
    """Metadata about an export operation."""

    format_version: ExportFormatVersion = Field(default=ExportFormatVersion.V5_0)
    exported_at: datetime


class ChatPortableImportDocumentSession(BaseModel):
    """Portable session metadata accepted by the ZIP import use case.

    title is optional (default None): the TOML export path (toml_export.py's
    _drop_none) omits any key whose value is null, so a session with no title
    arrives as a document missing this key entirely, not as an explicit null.
    """

    id: SessionId
    user_id: UserId
    title: str | None = None
    created_at: datetime | None = None
    last_activity: datetime | None = None
    revision: SessionRevision
    metadata: ChatSessionMetadata | None = None
    preview: str | None = None


class ChatPortableImportDocumentMessage(BaseModel):
    """Portable message metadata accepted by the ZIP import use case.

    session_id/user_id/parent_chat_message_id are optional (default None) for
    the same reason as ChatPortableImportDocumentSession.title: the TOML
    export path drops null-valued keys, so a root message's
    parent_chat_message_id (always null) arrives as a missing key.
    """

    id: MessageId
    role: MessageRole
    parts: list[ContentPart]
    session_id: SessionId | None = None
    user_id: UserId | None = None
    parent_chat_message_id: MessageId | None = None
    continuation_source_message_id: MessageId | None = None
    deleted_source_message_id: MessageId | None = None
    edited_source_message_id: MessageId | None = None
    created_at: datetime | None = None
    generation_request: GenerationRequestSnapshot | None = None
    generation_result: GenerationResult | None = None
    generation_telemetry: GenerationTelemetry | None = None


class ChatPortableImportDocument(BaseModel):
    """Portable chat document accepted by the ZIP import use case."""

    export_info: ExportInfo
    session: ChatPortableImportDocumentSession
    messages: list[ChatPortableImportDocumentMessage]
    workflow_execution_history: object | None = None
