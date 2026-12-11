"""Tests for synchronous chat persistence error propagation."""

import io
from unittest.mock import AsyncMock

import pytest
from fastapi import UploadFile

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.response import ErrorResponseData
from filomesa.infrastructure.error_handlers import ErrorHandler
from filomesa.presentation.api.chat_import import import_chat_session_zip
from filomesa.presentation.api.chat_session_mutations import save_chat_session
from filomesa.presentation.schemas.requests.chat import CreateChatSessionRequest
from filomesa.usecase.chat.save_chat_messages import SaveChatMessagesUseCase
from filomesa.usecase.export.import_chat_with_media import ImportChatWithMediaUseCase
from tests.settings_factory import make_test_settings


def _assert_constraint_conflict(error: AppException) -> None:
    response = ErrorHandler.to_http_exception(error)
    response_data = ErrorResponseData.model_validate(response.detail)

    assert response.status_code == 409
    assert response_data.error_code == DatabaseErrorCode.CONSTRAINT_VIOLATION


@pytest.mark.asyncio
async def test_save_chat_session_propagates_uow_constraint_error_to_existing_http_mapping(
    sample_user: User,
) -> None:
    """The save route leaves the UoW error for the existing AppException handler."""
    usecase = AsyncMock(spec=SaveChatMessagesUseCase)
    error = AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "Database constraint violation")
    usecase.execute.side_effect = error

    with pytest.raises(AppException) as exc_info:
        await save_chat_session(
            CreateChatSessionRequest(session_title="constraint", messages=[]),
            sample_user,
            usecase,
        )

    assert exc_info.value is error
    _assert_constraint_conflict(exc_info.value)


@pytest.mark.asyncio
async def test_zip_import_propagates_uow_constraint_error_to_existing_http_mapping(
    sample_user: User,
) -> None:
    """The ZIP import route leaves the UoW error for the existing AppException handler."""
    usecase = AsyncMock(spec=ImportChatWithMediaUseCase)
    error = AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "Database constraint violation")
    usecase.execute.side_effect = error

    with pytest.raises(AppException) as exc_info:
        await import_chat_session_zip(
            file=UploadFile(file=io.BytesIO(b"archive"), filename="chat.zip"),
            current_user=sample_user,
            usecase=usecase,
            settings=make_test_settings(),
        )

    assert exc_info.value is error
    _assert_constraint_conflict(exc_info.value)
