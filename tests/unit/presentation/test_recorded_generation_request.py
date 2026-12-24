"""API outputs carry the generation request as it is recorded, without filled-in nulls."""

from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot
from filomesa.presentation.schemas.responses.chat import ChatMessageResponse
from filomesa.usecase.chat.persisted_chat_message_stream_payload import PersistedChatMessageStreamPayload

_SCHEMA = {"type": "object", "properties": {"a": {"type": ["string", "null"], "default": None}}}
_RESPONSE_FORMAT = {"type": "json_schema", "json_schema": {"name": "response", "schema": _SCHEMA}}
_RECORD = {"model": "m", "chat_params": {"response_format": _RESPONSE_FORMAT}}


def test_api_outputs_keep_only_recorded_keys() -> None:
    snapshot = GenerationRequestSnapshot(
        model="m", chat_params=ChatParams.model_validate({"response_format": _RESPONSE_FORMAT})
    )

    for model in (ChatMessageResponse, PersistedChatMessageStreamPayload):
        output = model.model_construct(generation_request=snapshot).model_dump(
            mode="json", include={"generation_request"}
        )

        assert output == {"generation_request": _RECORD}, model.__name__
