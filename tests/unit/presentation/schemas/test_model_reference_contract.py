"""Contract tests for model-reference request schemas."""

from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from filomesa.presentation.schemas.requests.chat_completion import ChatCompletionRequest
from filomesa.presentation.schemas.requests.durable_chat import SendChatMessageRequest
from filomesa.presentation.schemas.requests.model_management import (
    LoadModelRequest,
    UnloadModelRequest,
)


@pytest.mark.parametrize("schema", [LoadModelRequest, UnloadModelRequest])
def test_model_management_schemas_do_not_expose_provider(schema: type[BaseModel]) -> None:
    """Model-management requests already use a single model field."""
    assert "provider" not in schema.model_fields


def test_chat_completion_schema_does_not_expose_provider() -> None:
    """Chat completion exposes the provider only through model."""
    assert "provider" not in ChatCompletionRequest.model_fields


def test_send_message_schema_does_not_expose_provider() -> None:
    """Send-message exposes the provider only through model."""
    assert "provider" not in SendChatMessageRequest.model_fields


@pytest.mark.parametrize("model", ["gpt-4o", "openai/gpt-4o"])
def test_chat_completion_rejects_removed_provider_field(model: str) -> None:
    """The removed provider field is rejected even when it does not conflict."""
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": "Hello"}],
        "provider": "openai",
    }

    with pytest.raises(ValidationError):
        ChatCompletionRequest.model_validate(payload)


@pytest.mark.parametrize("model", ["gpt-4o", "openai/gpt-4o"])
def test_send_message_rejects_removed_provider_field(model: str) -> None:
    """Send-message rejects provider regardless of model qualification."""
    payload: dict[str, Any] = {
        "model": model,
        "provider": "openai",
        "message": {
            "role": "user",
            "parts": [{"type": "text", "text": "Hello"}],
        },
    }

    with pytest.raises(ValidationError):
        SendChatMessageRequest.model_validate(payload)
