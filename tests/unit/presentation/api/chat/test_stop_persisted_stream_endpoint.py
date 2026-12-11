"""Tests for the stop_persisted_stream API endpoint."""

import uuid
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_contract import TerminalActionSettlement
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind, RuntimeSelectionKind
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.api.chat_message_stop import router as chat_message_stop_router
from filomesa.presentation.dependencies.usecase_dependencies import get_stop_persisted_stream_usecase
from filomesa.usecase.chat.stop_persisted_stream import (
    StopPersistedStreamUseCase,
    StopPersistedStreamUseCaseResponse,
)
from tests.factories import make_http_test_client, make_typed_double


@pytest.fixture
def mock_stop_persisted_stream_usecase() -> StopPersistedStreamUseCase:
    return make_typed_double(StopPersistedStreamUseCase)


def _build_app(mock_usecase: AsyncMock, sample_user: User) -> FastAPI:
    app = FastAPI()
    add_exception_handlers(app)
    app.include_router(chat_message_stop_router)
    app.dependency_overrides[get_current_user] = lambda: sample_user
    app.dependency_overrides[get_stop_persisted_stream_usecase] = lambda: mock_usecase
    return app


def test_stop_persisted_stream_returns_persisted_result(
    mock_stop_persisted_stream_usecase: AsyncMock,
    sample_user: User,
) -> None:
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    action_id = uuid.uuid4()
    mock_stop_persisted_stream_usecase.execute.return_value = StopPersistedStreamUseCaseResponse(
        result=TerminalActionSettlement(
            action_id=action_id,
            action_kind=DurableActionKind.SEND,
            session_id=session_id,
            revision=2,
            settlement_generation=3,
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=assistant_message_id,
            terminal_result={"status": "persisted"},
        )
    )
    app = _build_app(mock_stop_persisted_stream_usecase, sample_user)
    client = make_http_test_client(app)

    response = client.post(
        f"/api/sessions/{session_id}/messages/{assistant_message_id}/stop",
        json={"action_id": str(action_id)},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "terminal-complete"
    assert body["action_kind"] == "send"
    assert body["revision"] == 2
    assert body["settlement_generation"] == 3
    assert body["session_id"] == str(session_id)
    assert body["selected_message_id"] == str(assistant_message_id)
    assert mock_stop_persisted_stream_usecase.execute.call_args.args[0].action_id == action_id


def test_stop_persisted_stream_maps_not_found_to_404(
    mock_stop_persisted_stream_usecase: AsyncMock,
    sample_user: User,
) -> None:
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    action_id = uuid.uuid4()
    mock_stop_persisted_stream_usecase.execute.side_effect = AppException(
        ChatErrorCode.STREAM_NOT_FOUND, "no such stream"
    )
    app = _build_app(mock_stop_persisted_stream_usecase, sample_user)
    client = make_http_test_client(app)

    response = client.post(
        f"/api/sessions/{session_id}/messages/{assistant_message_id}/stop",
        json={"action_id": str(action_id)},
    )

    assert response.status_code == 404


def test_stop_persisted_stream_maps_stop_failed_to_500(
    mock_stop_persisted_stream_usecase: AsyncMock,
    sample_user: User,
) -> None:
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    action_id = uuid.uuid4()
    mock_stop_persisted_stream_usecase.execute.side_effect = AppException(
        ChatErrorCode.STREAM_STOP_FAILED, "persist timed out"
    )
    app = _build_app(mock_stop_persisted_stream_usecase, sample_user)
    client = make_http_test_client(app)

    response = client.post(
        f"/api/sessions/{session_id}/messages/{assistant_message_id}/stop",
        json={"action_id": str(action_id)},
    )

    assert response.status_code == 500
    assert response.json()["error_code"] == "error.chat.streamStopFailed"
