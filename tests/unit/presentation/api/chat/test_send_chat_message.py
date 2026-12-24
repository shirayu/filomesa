import json
import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from starlette.requests import Request

from filomesa.domain.entities.user import User
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.durable_action_contract import (
    ContinueActionTarget,
    SendActionTarget,
)
from filomesa.domain.value_objects.durable_action_target import edited_content_digest
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.api.chat_messages import continue_assistant_message, send_chat_message
from filomesa.presentation.api.chat_messages import router as chat_messages_router
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_continue_assistant_message_usecase,
    get_send_chat_message_usecase,
)
from filomesa.presentation.schemas.requests.chat import (
    SaveChatMessageRequest,
)
from filomesa.presentation.schemas.requests.durable_chat import (
    ContinueAssistantMessageRequest,
    SendChatMessageRequest,
)
from filomesa.presentation.streaming import serialize_chat_stream_event
from filomesa.usecase.chat.continue_assistant_message import (
    ContinueAssistantMessageUseCase,
    ContinueAssistantMessageUseCaseResponse,
)
from filomesa.usecase.chat.send_chat_message import (
    SendChatMessageUseCase,
    SendChatMessageUseCaseResponse,
)
from tests.factories import make_http_test_client, make_typed_double, validate_json_object
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture


class TestSendChatMessageEndpoint:
    @pytest.fixture
    def mock_send_chat_message_usecase(self) -> SendChatMessageUseCase:
        return make_typed_double(SendChatMessageUseCase)

    @pytest.mark.asyncio
    async def test_send_chat_message_success(
        self,
        mock_send_chat_message_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        session_id = uuid.uuid4()
        message_id = uuid.uuid4()
        assistant_message_id = uuid.uuid4()

        async def mock_generator():
            yield event_from_sse_fixture("chunk")

        mock_send_chat_message_usecase.execute.return_value = SendChatMessageUseCaseResponse(
            completion=mock_generator(),
        )

        request = SendChatMessageRequest(
            action_kind=DurableActionKind.SEND,
            target=SendActionTarget(
                action_kind=DurableActionKind.SEND,
                user_message_id=message_id,
                parent_message_id=None,
                assistant_message_id=assistant_message_id,
            ),
            model="openai/gpt-4",
            params=ChatParams(),
            assistant_message_id=assistant_message_id,
            expected_revision=1,
            capabilities=ModelCapabilities(image_input=CapabilitySupport.UNSUPPORTED),
            chat_prompt_config=None,
            message=SaveChatMessageRequest(
                id=message_id,
                role=MessageRole.USER,
                parts=[TextPart(type=ContentPartType.TEXT, text="Hello")],
                generation_request=None,
                generation_result=None,
                generation_telemetry=None,
                continuation_source_message_id=None,
                edited_source_message_id=None,
                parent_chat_message_id=None,
                created_at=datetime.now(UTC),
            ),
        )

        response = await send_chat_message(
            http_request=Request({"type": "http", "path": "/api/test", "headers": []}),
            session_id=session_id,
            request=request,
            current_user=sample_user,
            usecase=mock_send_chat_message_usecase,
        )

        assert isinstance(response, StreamingResponse)
        mock_send_chat_message_usecase.execute.assert_awaited_once()

        usecase_request = mock_send_chat_message_usecase.execute.await_args[0][0]
        assert usecase_request.session_id == session_id
        assert usecase_request.user_id == sample_user.id
        assert usecase_request.model_identifier == ModelIdentifier.parse("openai/gpt-4")
        assert usecase_request.capabilities.image_input == CapabilitySupport.UNSUPPORTED
        assert usecase_request.message.id == message_id
        assert usecase_request.assistant_message_id == assistant_message_id
        assert usecase_request.chat_prompt_config is None
        chunks = [chunk async for chunk in response.body_iterator]
        assert all(isinstance(chunk, str) for chunk in chunks)
        assert chunks == [serialize_chat_stream_event(event_from_sse_fixture("chunk"))]

    @pytest.mark.asyncio
    async def test_send_chat_message_api_deserialization(
        self,
        mock_send_chat_message_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        session_id = uuid.uuid4()
        message_id = uuid.uuid4()
        assistant_message_id = uuid.uuid4()

        async def mock_generator():
            yield event_from_sse_fixture("chunk")

        mock_send_chat_message_usecase.execute.return_value = SendChatMessageUseCaseResponse(
            completion=mock_generator(),
        )

        app = FastAPI()
        app.include_router(chat_messages_router)
        add_exception_handlers(app)

        async def override_current_user() -> User:
            return sample_user

        app.dependency_overrides[get_current_user] = override_current_user
        app.dependency_overrides[get_send_chat_message_usecase] = lambda: mock_send_chat_message_usecase

        client = make_http_test_client(app)

        payload = {
            "action_kind": "send",
            "target": {
                "action_kind": "send",
                "user_message_id": str(message_id),
                "parent_message_id": None,
                "assistant_message_id": str(assistant_message_id),
            },
            "model": "openai/gpt-4",
            "chat_prompt_config": {"history_message_count": 2},
            "params": {},
            "assistant_message_id": str(assistant_message_id),
            "expected_revision": 1,
            "capabilities": {
                "image_input": "unsupported",
                "image_output": "unknown",
                "audio_input": "supported",
                "audio_output": "unknown",
            },
            "message": {
                "id": str(message_id),
                "role": "user",
                "parts": [{"type": "text", "text": "Hello"}],
                "created_at": datetime.now(UTC).isoformat(),
            },
        }

        response = client.post(f"/api/sessions/{session_id}/messages", json=payload)
        assert response.status_code == 200

        invalid_schema_payload = {
            **payload,
            "params": {
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "response", "schema": {"type": "json_schema"}},
                }
            },
        }
        response_invalid_schema = client.post(f"/api/sessions/{session_id}/messages", json=invalid_schema_payload)
        assert response_invalid_schema.status_code == 422
        mock_send_chat_message_usecase.execute.assert_awaited_once()

        usecase_request = mock_send_chat_message_usecase.execute.await_args[0][0]
        assert usecase_request.capabilities.image_input == CapabilitySupport.UNSUPPORTED
        assert usecase_request.capabilities.audio_input == CapabilitySupport.SUPPORTED
        assert usecase_request.capabilities.audio_output == CapabilitySupport.UNKNOWN
        assert usecase_request.assistant_message_id == assistant_message_id

        missing_prompt_config = dict(payload)
        del missing_prompt_config["chat_prompt_config"]
        assert client.post(f"/api/sessions/{session_id}/messages", json=missing_prompt_config).status_code == 422
        client_provenance: dict[str, Any] = {
            **payload,
            "context_selection": {"message_ids": [], "selected_message_count": 0},
        }
        assert client.post(f"/api/sessions/{session_id}/messages", json=client_provenance).status_code == 422

        mock_send_chat_message_usecase.execute.reset_mock()
        assistant_message_id_no_caps = uuid.uuid4()
        payload_no_caps = {
            "action_kind": "send",
            "target": {
                "action_kind": "send",
                "user_message_id": str(message_id),
                "parent_message_id": None,
                "assistant_message_id": str(assistant_message_id_no_caps),
            },
            "model": "openai/gpt-4",
            "chat_prompt_config": None,
            "params": {},
            "assistant_message_id": str(assistant_message_id_no_caps),
            "expected_revision": 1,
            "message": {
                "id": str(message_id),
                "role": "user",
                "parts": [{"type": "text", "text": "Hello"}],
                "created_at": datetime.now(UTC).isoformat(),
            },
        }
        response_no_caps = client.post(f"/api/sessions/{session_id}/messages", json=payload_no_caps)
        assert response_no_caps.status_code == 200
        usecase_request = mock_send_chat_message_usecase.execute.await_args[0][0]
        assert usecase_request.capabilities.image_input == CapabilitySupport.UNKNOWN

        from filomesa.domain.errors.codes import ValidationErrorCode

        mock_send_chat_message_usecase.execute.reset_mock()
        mock_send_chat_message_usecase.execute.side_effect = AppException(
            ValidationErrorCode.FIELD_INVALID,
            "Model does not support vision/image inputs.",
        )
        response_err = client.post(f"/api/sessions/{session_id}/messages", json=payload)
        assert response_err.status_code == 422
        payload_err = validate_json_object(response_err.json())
        assert payload_err["error_code"] == "error.validation.fieldInvalid"
        detail = payload_err["detail"]
        assert isinstance(detail, str)
        assert "does not support vision/image inputs" in detail


class TestContinueAssistantMessageEndpoint:
    @pytest.fixture
    def mock_continue_assistant_message_usecase(self) -> ContinueAssistantMessageUseCase:
        return make_typed_double(ContinueAssistantMessageUseCase)

    @pytest.mark.asyncio
    async def test_continue_assistant_message_success(
        self,
        mock_continue_assistant_message_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        session_id = uuid.uuid4()
        message_id = uuid.uuid4()
        assistant_message_id = uuid.uuid4()

        async def mock_generator():
            yield event_from_sse_fixture("chunk")

        mock_continue_assistant_message_usecase.execute.return_value = ContinueAssistantMessageUseCaseResponse(
            completion=mock_generator(),
        )

        request = ContinueAssistantMessageRequest(
            target=ContinueActionTarget(
                action_kind=DurableActionKind.CONTINUE,
                source_assistant_message_id=message_id,
                parent_message_id=None,
                assistant_message_id=assistant_message_id,
                delete_source=True,
                edited_content_digest=edited_content_digest("Edited prefix"),
            ),
            assistant_message_id=assistant_message_id,
            expected_revision=1,
            edited_content="Edited prefix",
            delete_source_after_continue=True,
            model="openai/gpt-4",
            chat_prompt_config=None,
            params=ChatParams(temperature=0.5),
            capabilities=ModelCapabilities(image_input=CapabilitySupport.UNSUPPORTED),
        )

        response = await continue_assistant_message(
            request_context=Request({"type": "http", "path": "/api/test", "headers": []}),
            session_id=session_id,
            message_id=message_id,
            request=request,
            current_user=sample_user,
            usecase=mock_continue_assistant_message_usecase,
        )

        assert isinstance(response, StreamingResponse)
        mock_continue_assistant_message_usecase.execute.assert_awaited_once()
        usecase_request = mock_continue_assistant_message_usecase.execute.await_args[0][0]
        assert usecase_request.session_id == session_id
        assert usecase_request.source_message_id == message_id
        assert usecase_request.assistant_message_id == assistant_message_id
        assert usecase_request.user_id == sample_user.id
        assert usecase_request.edited_content == "Edited prefix"
        assert usecase_request.delete_source_after_continue is True
        assert usecase_request.model_identifier == ModelIdentifier.parse("openai/gpt-4")
        assert usecase_request.params.temperature == 0.5
        assert usecase_request.capabilities.image_input == CapabilitySupport.UNSUPPORTED

    def test_continue_assistant_message_api_deserialization(
        self,
        mock_continue_assistant_message_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        session_id = uuid.uuid4()
        message_id = uuid.uuid4()
        assistant_message_id = uuid.uuid4()

        async def mock_generator():
            yield event_from_sse_fixture("chunk")

        mock_continue_assistant_message_usecase.execute.return_value = ContinueAssistantMessageUseCaseResponse(
            completion=mock_generator(),
        )

        app = FastAPI()
        app.include_router(chat_messages_router)
        add_exception_handlers(app)

        async def override_current_user() -> User:
            return sample_user

        app.dependency_overrides[get_current_user] = override_current_user
        app.dependency_overrides[get_continue_assistant_message_usecase] = lambda: (
            mock_continue_assistant_message_usecase
        )
        client = make_http_test_client(app)

        payload = {
            "target": {
                "action_kind": "continue",
                "source_assistant_message_id": str(message_id),
                "parent_message_id": None,
                "assistant_message_id": str(assistant_message_id),
                "delete_source": True,
                "edited_content_digest": edited_content_digest("Edited prefix"),
            },
            "assistant_message_id": str(assistant_message_id),
            "expected_revision": 1,
            "edited_content": "Edited prefix",
            "delete_source_after_continue": True,
            "model": "openai/gpt-4",
            "chat_prompt_config": {"history_message_count": 2},
            "params": {"temperature": 0.5},
            "capabilities": {"image_input": "unsupported"},
            "provider_request_patch": {
                "params": {"top_p": 0.9},
                "request_messages_mode": "append",
                "request_messages": [{"role": "assistant", "parts": [{"type": "text", "text": "provider only"}]}],
            },
        }

        response = client.post(f"/api/sessions/{session_id}/messages/{message_id}/continue", json=payload)

        assert response.status_code == 200
        mock_continue_assistant_message_usecase.execute.assert_awaited_once()
        usecase_request = mock_continue_assistant_message_usecase.execute.await_args[0][0]
        assert usecase_request.assistant_message_id == assistant_message_id
        assert usecase_request.edited_content == "Edited prefix"
        assert usecase_request.delete_source_after_continue is True
        assert usecase_request.provider_request_patch is not None
        assert usecase_request.provider_request_patch.params.top_p == 0.9
        assert usecase_request.chat_prompt_config.history_message_count == 2
        assert usecase_request.provider_request_patch.request_messages_mode == "append"
        assert usecase_request.provider_request_patch.request_messages[0].role == MessageRole.ASSISTANT

        missing_prompt_config = dict(payload)
        del missing_prompt_config["chat_prompt_config"]
        assert (
            client.post(
                f"/api/sessions/{session_id}/messages/{message_id}/continue",
                json=missing_prompt_config,
            ).status_code
            == 422
        )
        client_provenance: dict[str, Any] = {
            **payload,
            "context_selection": {"message_ids": [], "selected_message_count": 0},
        }
        assert (
            client.post(
                f"/api/sessions/{session_id}/messages/{message_id}/continue",
                json=client_provenance,
            ).status_code
            == 422
        )

    def test_continue_assistant_message_streams_persisted_metadata(
        self,
        mock_continue_assistant_message_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        session_id = uuid.uuid4()
        message_id = uuid.uuid4()
        persisted_id = uuid.uuid4()
        assistant_message_id = uuid.uuid4()

        async def mock_generator():
            yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":" suffix"}}]}\n\n')
            yield event_from_sse_fixture(
                'data: {"type":"metadata","persisted_message":{'
                f'"id":"{persisted_id}",'
                '"parent_chat_message_id":null,'
                f'"continuation_source_message_id":"{message_id}",'
                f'"deleted_source_message_id":"{message_id}"'
                "}}\n\n"
            )
            yield event_from_sse_fixture("data: [DONE]\n\n")

        mock_continue_assistant_message_usecase.execute.return_value = ContinueAssistantMessageUseCaseResponse(
            completion=mock_generator(),
        )

        app = FastAPI()
        app.include_router(chat_messages_router)
        add_exception_handlers(app)

        async def override_current_user() -> User:
            return sample_user

        app.dependency_overrides[get_current_user] = override_current_user
        app.dependency_overrides[get_continue_assistant_message_usecase] = lambda: (
            mock_continue_assistant_message_usecase
        )
        client = make_http_test_client(app)

        with client.stream(
            "POST",
            f"/api/sessions/{session_id}/messages/{message_id}/continue",
            json={
                "target": {
                    "action_kind": "continue",
                    "source_assistant_message_id": str(message_id),
                    "parent_message_id": None,
                    "assistant_message_id": str(assistant_message_id),
                    "delete_source": True,
                    "edited_content_digest": edited_content_digest("Edited prefix"),
                },
                "assistant_message_id": str(assistant_message_id),
                "expected_revision": 1,
                "edited_content": "Edited prefix",
                "delete_source_after_continue": True,
                "model": "openai/gpt-4",
                "chat_prompt_config": None,
                "params": {},
            },
        ) as response:
            body = response.read().decode()

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        metadata_payload = json.loads(body.split("data: ", 2)[2].split("\n", 1)[0])
        assert metadata_payload["persisted_message"]["id"] == str(persisted_id)
        assert metadata_payload["persisted_message"]["deleted_source_message_id"] == str(message_id)
        assert "data: [DONE]" in body

    def test_continue_assistant_message_rejects_system_provider_patch_message(
        self,
        mock_continue_assistant_message_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        app = FastAPI()
        app.include_router(chat_messages_router)
        add_exception_handlers(app)

        async def override_current_user() -> User:
            return sample_user

        app.dependency_overrides[get_current_user] = override_current_user
        app.dependency_overrides[get_continue_assistant_message_usecase] = lambda: (
            mock_continue_assistant_message_usecase
        )
        client = make_http_test_client(app)

        response = client.post(
            f"/api/sessions/{uuid.uuid4()}/messages/{uuid.uuid4()}/continue",
            json={
                "assistant_message_id": str(uuid.uuid4()),
                "model": "openai/gpt-4",
                "chat_prompt_config": None,
                "params": {},
                "provider_request_patch": {
                    "request_messages": [{"role": "system", "parts": [{"type": "text", "text": "system"}]}],
                },
            },
        )

        assert response.status_code == 422
        mock_continue_assistant_message_usecase.execute.assert_not_awaited()
