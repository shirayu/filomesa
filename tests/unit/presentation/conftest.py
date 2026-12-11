"""Shared fixtures for tests/unit/presentation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.services.media_storage import (
    AudioProperties,
    BlobAttributes,
    ImageProperties,
    MediaObjectPage,
    StorageWriteHealthResult,
    StorageWriteHealthStatus,
)
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import DurationSeconds, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.chat.save_chat_messages import SaveChatMessagesUseCaseResponse
from filomesa.usecase.common.persisted_mutation_execution import PersistedMutationExecutionEvidence
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationConflictPolicy,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
)


class DummyStorage:
    """Mock storage service for testing sizes."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    async def put(
        self,
        key: MediaObjectKey,
        data: Any,
        content_type: str,
        *,
        attributes: BlobAttributes,
        image_properties: ImageProperties | None = None,
        audio_properties: AudioProperties | None = None,
    ) -> None:
        pass

    async def get(self, key: MediaObjectKey) -> bytes:
        key_str = key.to_wire_value()
        if key_str in self.files:
            return self.files[key_str]
        raise Exception("File not found")

    async def get_url(self, key: MediaObjectKey, expires_in: DurationSeconds | None = None) -> str:
        return ""

    async def list_objects(
        self, prefix: MediaObjectPrefix | None = None, *, limit: int = 100, cursor: str | None = None
    ) -> MediaObjectPage:
        return MediaObjectPage(items=(), next_cursor=None)

    async def move(self, src_key: MediaObjectKey, dst_key: MediaObjectKey) -> None:
        pass

    async def move_prefix(self, src_prefix: MediaObjectPrefix, dst_prefix: MediaObjectPrefix) -> None:
        pass

    async def copy_prefix(self, src_prefix: MediaObjectPrefix, dst_prefix: MediaObjectPrefix) -> None:
        pass

    async def delete(self, key: MediaObjectKey) -> None:
        pass

    async def delete_prefix(self, prefix: MediaObjectPrefix) -> None:
        pass

    async def check_health(self) -> bool:
        return True

    async def check_write_health(self) -> StorageWriteHealthResult:
        return StorageWriteHealthResult(status=StorageWriteHealthStatus.OK)


@pytest.fixture
def current_user_id() -> UserId:
    return uuid.UUID("11111111-1111-1111-1111-111111111111")


@pytest.fixture
def current_user(current_user_id: UserId) -> User:
    return User(
        id=current_user_id,
        username="testuser",
        email="test@example.com",
        role=UserRole.USER,
        is_active=True,
    )


@pytest.fixture
def mock_storage() -> DummyStorage:
    return DummyStorage()


@pytest.fixture
def mock_save_chat_messages_usecase() -> MagicMock:
    usecase = MagicMock()
    usecase.execute = AsyncMock()
    now = datetime.now(UTC)
    session = ChatSession(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Test session",
        created_at=now,
        last_activity=now,
    )
    usecase.execute.return_value = SaveChatMessagesUseCaseResponse(
        media_part_metadata={},
        session=session,
        saved_messages=[],
        evidence=PersistedMutationExecutionEvidence(
            mutation_id=PersistedMutationId.CREATE_SESSION,
            persisted_step_kind=PersistedMutationStepKind.SESSION_CREATE,
            conflict_policy=PersistedMutationConflictPolicy.CREATE_ONLY,
            source=PersistedMutationRevisionBatonSource.CREATED_SESSION,
            caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
            session_id=session.id,
            session_revision=session.revision,
            replayed=False,
        ),
    )
    return usecase
