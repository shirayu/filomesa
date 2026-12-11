"""Chat-related SQLModel database models."""

from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Text, event, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import JSON, Field, SQLModel  # pyright: ignore[reportUnknownVariableType]

from filomesa.domain.value_objects.identifiers import (
    ChatImportSourceHash,
    MessageId,
    SearchIndexText,
    SessionId,
    SessionRevision,
    UserId,
    generate_message_id,
    generate_session_id,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.model_utils import (
    ensure_utc_timezone as _ensure_utc_timezone,
)
from filomesa.infrastructure.database.model_utils import (
    utc_datetime_column as _utc_datetime_column,
)


class ChatSession(SQLModel, table=True):
    """Chat session model for storing conversation sessions."""

    __tablename__: ClassVar[str] = "chat_sessions"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        Index(
            "uq_chat_sessions_user_import_source_hash",
            "user_id",
            "import_source_hash",
            unique=True,
            postgresql_where=text("import_source_hash IS NOT NULL"),
        ),
    )

    id: SessionId | None = Field(default_factory=generate_session_id, primary_key=True)
    user_id: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    title: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    last_activity: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    revision: SessionRevision = Field(default=1, nullable=False)
    session_metadata: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    import_source_hash: ChatImportSourceHash | None = Field(default=None, sa_column=Column(Text, nullable=True))


event.listen(ChatSession, "load", _ensure_utc_timezone)


class ChatMessage(SQLModel, table=True):
    """Chat message model for storing individual messages."""

    __tablename__: ClassVar[str] = "chat_messages"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (CheckConstraint("jsonb_typeof(parts) = 'array'", name="ck_chat_messages_parts_array"),)

    id: MessageId | None = Field(default_factory=generate_message_id, primary_key=True)
    session_id: SessionId = Field(
        sa_column=Column(ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    user_id: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    role: MessageRole = Field(index=True)
    parts: list[Any] = Field(sa_column=Column(JSONB, nullable=False, server_default=text("'[]'::jsonb")))
    text_content: SearchIndexText = Field(sa_column=Column(Text, nullable=False, server_default=text("''")))
    continuation_source_message_id: MessageId | None = Field(
        default=None,
        sa_column=Column(ForeignKey("chat_messages.id", ondelete="SET NULL"), nullable=True, index=True),
    )
    deleted_source_message_id: MessageId | None = Field(default=None, nullable=True, index=True)
    deleted_source_replay_snapshot: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    edited_source_message_id: MessageId | None = Field(
        default=None,
        sa_column=Column(ForeignKey("chat_messages.id", ondelete="SET NULL"), nullable=True, index=True),
    )
    parent_chat_message_id: MessageId | None = Field(
        default=None,
        sa_column=Column(ForeignKey("chat_messages.id", ondelete="SET NULL"), nullable=True, index=True),
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    generation_request: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    generation_result: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    generation_telemetry: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))


event.listen(ChatMessage, "load", _ensure_utc_timezone)
