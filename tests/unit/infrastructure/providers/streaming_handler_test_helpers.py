"""Shared helpers for StreamingChatHandler tests."""

from __future__ import annotations

import json
from typing import Any

from filomesa.domain.value_objects.chat_request import ChatStreamRequest


def build_api_payload(request: ChatStreamRequest, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": request.model,
        "messages": [message.model_dump() for message in request.messages],
    }
    payload.update(overrides)
    return payload


def decode_sse_json(chunk: str) -> dict[str, Any]:
    return json.loads(chunk.replace("data: ", "").strip())
