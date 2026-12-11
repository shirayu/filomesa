"""Tests for streaming running chat model endpoints."""

from collections.abc import AsyncGenerator
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse

from filomesa.domain.entities.user import User
from filomesa.infrastructure.error_context import get_current_error_occurrence_context
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.api.chat_models import router as chat_models_router
from filomesa.presentation.api.chat_models import stream_running_models
from filomesa.presentation.dependencies.usecase_dependencies import get_stream_running_models_usecase
from filomesa.usecase.chat import StreamRunningModelsUseCase, StreamRunningModelsUseCaseResponse
from filomesa.usecase.chat.stream_running_models import RunningModelLoading, StreamRunningModelsUseCaseRequest
from tests.factories import make_http_test_client

_NEVER_YIELDS = False
"""Named false flag so an empty async stream remains visible to static analysis."""


def _request() -> Request:
    settings = SimpleNamespace(environment="development", error_debug_details_enabled=False)
    app = SimpleNamespace(state=SimpleNamespace(settings=settings))
    return Request({"type": "http", "path": "/api/models/running/stream", "headers": [], "app": app})


class TestStreamRunningModelsEndpoint:
    @pytest.mark.asyncio
    async def test_stream_running_models_returns_streaming_response(self, sample_user: User) -> None:
        """Endpoint should return a StreamingResponse whose body contains SSE events."""
        mock_usecase = MagicMock(spec=StreamRunningModelsUseCase)
        observed_contexts: list[object] = []

        async def _gen(
            _request: StreamRunningModelsUseCaseRequest,
        ) -> AsyncGenerator[StreamRunningModelsUseCaseResponse]:
            observed_contexts.append(get_current_error_occurrence_context())
            yield StreamRunningModelsUseCaseResponse(
                running_models=["provider-a/model-x"], catalog_refresh_required=True
            )
            yield StreamRunningModelsUseCaseResponse(
                running_models=["provider-a/model-x", "provider-a/model-y"],
                loading_models=[
                    RunningModelLoading(
                        model_id="provider-a/model-z",
                        progress_fraction=0.5,
                        message="Loading",
                        loading_elapsed_ms=1234,
                    )
                ],
                paused_models=["provider-a/model-w"],
                catalog_refresh_required=False,
            )

        mock_usecase.execute = _gen

        response = await stream_running_models(sample_user, mock_usecase, http_request=_request())

        assert isinstance(response, StreamingResponse)
        assert response.media_type == "text/event-stream"
        assert response.headers["cache-control"] == "no-cache"

        chunks: list[bytes] = []
        async for raw_chunk in response.body_iterator:
            chunk: object = raw_chunk
            if isinstance(chunk, bytes):
                chunks.append(chunk)
            elif isinstance(chunk, str):
                chunks.append(chunk.encode())
            else:
                chunks.append(chunk.tobytes())
        body = b"".join(chunks).decode()

        assert (
            'data: {"running_models":["provider-a/model-x"],"loading_models":[],'
            '"paused_models":[],"catalog_refresh_required":true}' in body
        )
        assert (
            'data: {"running_models":["provider-a/model-x","provider-a/model-y"],'
            '"loading_models":[{"model_id":"provider-a/model-z","progress_fraction":0.5,"message":"Loading","loading_elapsed_ms":1234}],'
            '"paused_models":["provider-a/model-w"],"catalog_refresh_required":false}'
        ) in body
        assert observed_contexts[0] is not None

    def test_capability_absence_returns_bodyless_204_before_streaming(self, sample_user: User) -> None:
        mock_usecase = MagicMock(spec=StreamRunningModelsUseCase)
        mock_usecase.supports_model_status_stream.return_value = False

        app = FastAPI()
        app.include_router(chat_models_router)
        add_exception_handlers(app)
        app.dependency_overrides[get_current_user] = lambda: sample_user
        app.dependency_overrides[get_stream_running_models_usecase] = lambda: mock_usecase

        response = make_http_test_client(app).get("/api/models/running/stream")

        assert response.status_code == 204
        assert response.content == b""
        assert "content-type" not in response.headers
        mock_usecase.execute.assert_not_called()

    def test_supported_empty_state_keeps_sse_response(self, sample_user: User) -> None:
        mock_usecase = MagicMock(spec=StreamRunningModelsUseCase)
        mock_usecase.supports_model_status_stream.return_value = True

        async def _gen(
            _request: StreamRunningModelsUseCaseRequest,
        ) -> AsyncGenerator[StreamRunningModelsUseCaseResponse]:
            if _NEVER_YIELDS:
                yield StreamRunningModelsUseCaseResponse(running_models=[], catalog_refresh_required=False)

        mock_usecase.execute = _gen
        app = FastAPI()
        app.include_router(chat_models_router)
        add_exception_handlers(app)
        app.dependency_overrides[get_current_user] = lambda: sample_user
        app.dependency_overrides[get_stream_running_models_usecase] = lambda: mock_usecase

        response = make_http_test_client(app).get("/api/models/running/stream")

        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        assert response.content == b""

    def test_openapi_declares_empty_204_response(self) -> None:
        app = FastAPI()
        app.include_router(chat_models_router)
        operation = app.openapi()["paths"]["/api/models/running/stream"]["get"]

        assert operation["responses"]["204"]["description"] == "No provider supports model status delivery"
        assert "content" not in operation["responses"]["204"]

    def test_stream_running_models_sse_via_http(self, sample_user: User) -> None:
        """GET /api/models/running/stream should return text/event-stream with SSE events."""
        mock_usecase = MagicMock(spec=StreamRunningModelsUseCase)

        async def _gen(
            _request: StreamRunningModelsUseCaseRequest,
        ) -> AsyncGenerator[StreamRunningModelsUseCaseResponse]:
            yield StreamRunningModelsUseCaseResponse(running_models=["p/m1"], catalog_refresh_required=False)

        mock_usecase.execute = _gen

        app = FastAPI()
        app.include_router(chat_models_router)
        add_exception_handlers(app)

        async def override_user() -> User:
            return sample_user

        async def override_usecase() -> StreamRunningModelsUseCase:
            return mock_usecase

        app.dependency_overrides[get_current_user] = override_user
        app.dependency_overrides[get_stream_running_models_usecase] = override_usecase

        client = make_http_test_client(app)
        response = client.get("/api/models/running/stream")
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        assert (
            'data: {"running_models":["p/m1"],"loading_models":[],"paused_models":[],"catalog_refresh_required":false}'
            in response.text
        )


def test_legacy_running_models_consumer_reads_additive_payload() -> None:
    """An old consumer that only knows `running_models` still parses the extended payload."""
    from pydantic import BaseModel

    class _LegacyEvent(BaseModel):
        running_models: list[str]

    payload = '{"running_models":["provider-a/model-x"],"catalog_refresh_required":true}'
    assert _LegacyEvent.model_validate_json(payload).running_models == ["provider-a/model-x"]


def test_long_message_is_truncated_not_rejected_and_nulls_are_emitted() -> None:
    from filomesa.presentation.schemas.responses.model_catalog import (
        RunningModelLoadingEntry,
        RunningModelsStreamEvent,
    )

    event = RunningModelsStreamEvent(
        running_models=[],
        loading_models=[
            RunningModelLoadingEntry(model_id="p/a", message="x" * 501),
            RunningModelLoadingEntry(model_id="p/b"),
        ],
        paused_models=[],
        catalog_refresh_required=False,
    )
    payload = event.model_dump(mode="json")
    assert payload["loading_models"] == [
        {"model_id": "p/a", "progress_fraction": None, "message": "x" * 500, "loading_elapsed_ms": None},
        {"model_id": "p/b", "progress_fraction": None, "message": None, "loading_elapsed_ms": None},
    ]


def test_openapi_registers_running_models_event_and_route_references_it() -> None:
    app = FastAPI()
    app.include_router(chat_models_router)
    operation = app.openapi()["paths"]["/api/models/running/stream"]["get"]
    schema = operation["responses"]["200"]["content"]["text/event-stream"]["schema"]
    assert schema == {"$ref": "#/components/schemas/RunningModelsStreamEvent"}


def test_loading_elapsed_ms_schema_keeps_nullable_nonnegative_integer_wire_shape() -> None:
    from filomesa.presentation.schemas.responses.model_catalog import RunningModelLoadingEntry

    schema = RunningModelLoadingEntry.model_json_schema()["properties"]["loading_elapsed_ms"]
    assert schema["anyOf"] == [
        {"description": "Duration in milliseconds", "minimum": 0, "type": "integer"},
        {"type": "null"},
    ]
    assert schema["default"] is None


def test_loading_elapsed_ms_accepts_old_frames_and_rejects_negative_or_fractional_values() -> None:
    import pytest
    from pydantic import ValidationError

    from filomesa.presentation.schemas.responses.model_catalog import RunningModelLoadingEntry

    assert RunningModelLoadingEntry.model_validate_json('{"model_id":"p/a"}').loading_elapsed_ms is None
    assert (
        RunningModelLoadingEntry.model_validate_json('{"model_id":"p/a","loading_elapsed_ms":0}').loading_elapsed_ms
        == 0
    )
    for bad in ("-1", "1.5"):
        with pytest.raises(ValidationError):
            RunningModelLoadingEntry.model_validate_json('{"model_id":"p/a","loading_elapsed_ms":' + bad + "}")
