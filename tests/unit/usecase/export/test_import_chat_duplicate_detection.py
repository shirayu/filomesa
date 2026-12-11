"""Tests for duplicate-archive detection during ZIP chat import."""

import uuid
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import ChatErrorCode, DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.export.import_chat_with_media import (
    ImportChatWithMediaUseCase,
    ImportChatWithMediaUseCaseRequest,
)
from tests.fakes.media_storage import FakeMediaStorage
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.export.test_import_chat_with_media import (
    _archive_payload,
    _ImageTransformer,
    _reversed_self_fk_archive,
)


@pytest.mark.asyncio
async def test_reimporting_identical_archive_is_rejected_as_duplicate() -> None:
    user_id = uuid.uuid4()
    archive, _, _ = _archive_payload(user_id)
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()
    usecase = ImportChatWithMediaUseCase(
        storage, uow, _ImageTransformer(), MediaSettings(), audio_sanitizer=MagicMock(spec=AudioSanitizerInterface)
    )

    first = await usecase.execute(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive))
    assert first.session.user_id == user_id

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive))

    assert exc_info.value.error_code == ChatErrorCode.IMPORT_DUPLICATE_ARCHIVE
    assert len(uow.chat_session_query._sessions) == 1


@pytest.mark.asyncio
async def test_reimporting_same_conversation_content_under_new_ids_is_still_rejected() -> None:
    """Duplicate detection must key on normalized content, not the volatile session/message ids."""
    user_id = uuid.uuid4()
    first_archive, _, _ = _archive_payload(user_id)
    second_archive, _, _ = _archive_payload(user_id)
    uow = StubUnitOfWork()
    usecase = ImportChatWithMediaUseCase(
        FakeMediaStorage(),
        uow,
        _ImageTransformer(),
        MediaSettings(),
        audio_sanitizer=MagicMock(spec=AudioSanitizerInterface),
    )

    await usecase.execute(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=first_archive))

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=second_archive))

    assert exc_info.value.error_code == ChatErrorCode.IMPORT_DUPLICATE_ARCHIVE


@pytest.mark.asyncio
async def test_duplicate_detected_only_at_commit_is_still_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulate a race where the pre-check misses a concurrently committed duplicate.

    The DB unique constraint is the actual source of truth for rejection; the
    pre-check is only an optimization to fail fast without persisting media.
    This reproduces what a real unique-constraint violation raises at commit
    (see filomesa/infrastructure/database/unit_of_work.py's classifier).
    """
    user_id = uuid.uuid4()
    archive, _, _ = _archive_payload(user_id)
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()

    async def commit_raises_unique_constraint_violation() -> None:
        raise AppException(DatabaseErrorCode.UNIQUE_CONSTRAINT_VIOLATION, "Database unique constraint violation")

    monkeypatch.setattr(uow, "commit", commit_raises_unique_constraint_violation)

    with pytest.raises(AppException) as exc_info:
        await ImportChatWithMediaUseCase(
            storage,
            uow,
            _ImageTransformer(),
            MediaSettings(),
            audio_sanitizer=MagicMock(spec=AudioSanitizerInterface),
        ).execute(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive))

    assert exc_info.value.error_code == ChatErrorCode.IMPORT_DUPLICATE_ARCHIVE
    assert storage.objects == {}


@pytest.mark.asyncio
async def test_duplicate_detected_during_session_create_flush_is_still_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unique errors raised by the repository's pre-commit flush retain the duplicate API contract."""
    user_id = uuid.uuid4()
    archive, _, _ = _archive_payload(user_id)
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()

    async def create_session_raises_unique_constraint_violation(_session: ChatSession) -> None:
        raise AppException(DatabaseErrorCode.UNIQUE_CONSTRAINT_VIOLATION, "Database unique constraint violation")

    monkeypatch.setattr(
        uow.chat_session_command,
        "create_session",
        create_session_raises_unique_constraint_violation,
    )

    with pytest.raises(AppException) as exc_info:
        await ImportChatWithMediaUseCase(
            storage, uow, _ImageTransformer(), MediaSettings(), audio_sanitizer=MagicMock(spec=AudioSanitizerInterface)
        ).execute(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive))

    assert exc_info.value.error_code == ChatErrorCode.IMPORT_DUPLICATE_ARCHIVE
    assert storage.objects == {}


@pytest.mark.asyncio
async def test_foreign_key_violation_at_commit_is_not_rejected_as_duplicate(monkeypatch: pytest.MonkeyPatch) -> None:
    """A FK violation at commit (e.g. a raced deletion of the importing user) must not be
    mislabeled as a duplicate-archive rejection; only UNIQUE_CONSTRAINT_VIOLATION is.
    """
    user_id = uuid.uuid4()
    archive, _, _ = _archive_payload(user_id)
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()

    async def commit_raises_constraint_violation() -> None:
        raise AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "Database constraint violation")

    monkeypatch.setattr(uow, "commit", commit_raises_constraint_violation)

    with pytest.raises(AppException) as exc_info:
        await ImportChatWithMediaUseCase(
            storage,
            uow,
            _ImageTransformer(),
            MediaSettings(),
            audio_sanitizer=MagicMock(spec=AudioSanitizerInterface),
        ).execute(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive))

    assert exc_info.value.error_code == DatabaseErrorCode.CONSTRAINT_VIOLATION
    assert storage.objects == {}


@pytest.mark.asyncio
async def test_different_archive_content_is_not_rejected_as_duplicate() -> None:
    user_id = uuid.uuid4()
    first_archive, _, _ = _archive_payload(user_id)
    uow = StubUnitOfWork()
    usecase = ImportChatWithMediaUseCase(
        FakeMediaStorage(),
        uow,
        _ImageTransformer(),
        MediaSettings(),
        audio_sanitizer=MagicMock(spec=AudioSanitizerInterface),
    )
    await usecase.execute(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=first_archive))

    second_archive = _reversed_self_fk_archive(user_id)
    result = await usecase.execute(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=second_archive))

    assert len(uow.chat_session_query._sessions) == 2
    assert result.session.user_id == user_id


@pytest.mark.asyncio
async def test_same_archive_content_for_different_user_is_not_rejected_as_duplicate() -> None:
    first_user_id = uuid.uuid4()
    second_user_id = uuid.uuid4()
    first_archive, _, _ = _archive_payload(first_user_id)
    second_archive, _, _ = _archive_payload(second_user_id)
    uow = StubUnitOfWork()
    usecase = ImportChatWithMediaUseCase(
        FakeMediaStorage(),
        uow,
        _ImageTransformer(),
        MediaSettings(),
        audio_sanitizer=MagicMock(spec=AudioSanitizerInterface),
    )

    await usecase.execute(ImportChatWithMediaUseCaseRequest(user_id=first_user_id, zip_data=first_archive))
    result = await usecase.execute(ImportChatWithMediaUseCaseRequest(user_id=second_user_id, zip_data=second_archive))

    assert result.session.user_id == second_user_id
    assert len(uow.chat_session_query._sessions) == 2
