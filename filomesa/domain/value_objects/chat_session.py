"""Chat session value object."""

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator

from filomesa.domain.constants import ChatTitleValidationSettings
from filomesa.domain.value_objects.identifiers import ChatImportSourceHash, SessionId, SessionRevision, UserId


class ChatSessionSort(StrEnum):
    """Closed ordering vocabulary for the authenticated session list."""

    LAST_ACTIVITY_DESC = "last_activity_desc"
    LAST_ACTIVITY_ASC = "last_activity_asc"
    CREATED_AT_DESC = "created_at_desc"
    CREATED_AT_ASC = "created_at_asc"
    TITLE_ASC = "title_asc"
    TITLE_DESC = "title_desc"


class ChatSessionMetadata(BaseModel):
    """Metadata describing additional session details."""

    message_count: int = Field(description="Total number of messages in session")
    models_used: list[str] | None = Field(default=None, description="List of models used in session")


class ChatSession(BaseModel):
    """Immutable chat session value object.

    Represents a chat conversation session with metadata.
    Immutable by design - cannot be modified after creation.
    """

    id: SessionId = Field(description="Unique session identifier")
    user_id: UserId = Field(description="User who owns this session")
    title: str | None = Field(
        default=None,
        description="Optional session title",
        max_length=ChatTitleValidationSettings.MAX_LENGTH,
    )

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    last_activity: datetime = Field(default_factory=lambda: datetime.now(UTC))
    revision: SessionRevision = Field(default=1, description="Monotonic optimistic concurrency revision")
    metadata: ChatSessionMetadata | None = Field(default=None, description="Additional session metadata")
    preview: str | None = Field(default=None, description="Bounded display-text preview for history exploration")
    import_source_hash: ChatImportSourceHash | None = Field(
        default=None,
        description="Hash of the normalized portable document this session was imported from, if any",
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str | None) -> str | None:
        """Validate and normalize title by trimming whitespace."""
        if v is None:
            return v
        trimmed = v.strip()
        if len(trimmed) < ChatTitleValidationSettings.MIN_LENGTH:
            raise ValueError("Title must be at least 1 character after trimming whitespace")
        return trimmed

    @classmethod
    def create(
        cls,
        session_id: SessionId,
        user_id: UserId,
        title: str | None = None,
        import_source_hash: ChatImportSourceHash | None = None,
    ) -> ChatSession:
        """Create a new chat session."""
        return cls(
            id=session_id,
            user_id=user_id,
            title=title,
            import_source_hash=import_source_hash,
        )

    def belongs_to_user(self, user_id: UserId) -> bool:
        """Check if session belongs to a specific user."""
        return self.user_id == user_id

    def with_next_revision(self) -> ChatSession:
        """Return a copy with the aggregate revision incremented."""
        return self.model_copy(update={"revision": self.revision + 1})
