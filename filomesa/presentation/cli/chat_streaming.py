import json
from typing import Any, cast

from openai.types.chat import ChatCompletionChunk
from pydantic import ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.generation_record import GenerationRecord
from filomesa.domain.value_objects.model_loading_stream_event import ModelLoadingStreamEvent
from filomesa.domain.value_objects.streaming_error import StreamingErrorData
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.constants import APIPrefix, APIRoute
from filomesa.presentation.schemas.responses.streaming import StreamingMetadataResponse


def stream_completion(
    client: Any, *, model: str, messages: list[dict[str, str]]
) -> tuple[str, GenerationRecord | None]:
    assistant_parts: list[str] = []
    streaming_metadata: StreamingMetadataResponse | None = None
    saw_output = False

    for event in client.request_sse(
        "POST",
        f"{APIPrefix.API}{APIRoute.CHAT_COMPLETIONS}",
        json_body={
            "model": model,
            "messages": messages,
            "stream": True,
            "stream_options": {"include_usage": True},
        },
    ):
        if event == "[DONE]":
            break

        payload = parse_stream_event(event)
        if isinstance(payload, StreamingMetadataResponse):
            streaming_metadata = payload
            continue

        if isinstance(payload, ModelLoadingStreamEvent):
            continue

        if isinstance(payload, StreamingErrorData):
            error = payload.error
            raise AppException(
                error.error_code,
                message=error.detail,
                context=error.context,
                workflow_error_policy=error.workflow_error_policy,
            )

        content = extract_chunk_text(payload)
        if content:
            rich_console.print_plain(content, style="white", end="")
            assistant_parts.append(content)
            saw_output = True

    if saw_output:
        rich_console.print_plain("")

    generation_record: GenerationRecord | None = None
    if streaming_metadata is not None:
        generation_record = GenerationRecord(
            request=streaming_metadata.generation_request,
            result=streaming_metadata.generation_result,
            telemetry=streaming_metadata.generation_telemetry,
        )

    return "".join(assistant_parts), generation_record


def parse_stream_event(
    raw_payload: str,
) -> ChatCompletionChunk | ModelLoadingStreamEvent | StreamingMetadataResponse | StreamingErrorData:
    try:
        payload = json.loads(raw_payload)
    except json.JSONDecodeError as exc:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message="Invalid streaming payload received from server",
        ) from exc

    if not isinstance(payload, dict):
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message="Streaming payload must be a JSON object",
        )
    payload_dict = cast(dict[str, Any], payload)

    try:
        metadata = StreamingMetadataResponse.model_validate(payload_dict)
    except ValidationError:
        metadata = None
    if metadata is not None and payload_dict.get("type") == "metadata":
        return metadata

    try:
        model_loading = ModelLoadingStreamEvent.model_validate(payload_dict)
    except ValidationError:
        model_loading = None
    if model_loading is not None and payload_dict.get("type") == "model_loading":
        return model_loading

    try:
        stream_error = StreamingErrorData.model_validate(payload_dict)
    except ValidationError:
        stream_error = None
    if stream_error is not None:
        return stream_error

    if "error" in payload_dict:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message="Unsupported streaming error received from server",
        )

    try:
        return ChatCompletionChunk.model_validate(payload_dict)
    except ValidationError as exc:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message="Unsupported streaming chunk received from server",
        ) from exc


def extract_chunk_text(chunk: ChatCompletionChunk) -> str:
    if not chunk.choices:
        return ""
    delta = chunk.choices[0].delta
    content = delta.content
    if content is None:
        return ""
    return content
