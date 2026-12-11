"""Value object describing where a media asset is used."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.identifiers import MessageId, SessionId
from filomesa.domain.value_objects.message_role import MessageRole


class MediaReference(BaseModel):
    """A single chat message that references a media asset."""

    model_config = ConfigDict(frozen=True)

    session_id: SessionId
    session_title: str | None
    message_id: MessageId
    message_role: MessageRole
    created_at: datetime
