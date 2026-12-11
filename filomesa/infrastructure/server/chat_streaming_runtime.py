"""Runtime application helpers for database-owned chat streaming settings."""

from starlette.datastructures import State

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import ChatStreamingSettings
from filomesa.infrastructure.config.models import ChatStreamingSettings as RuntimeChatStreamingSettings
from filomesa.infrastructure.config.settings import Settings


def apply_chat_streaming_runtime_settings(state: State, chat_streaming: ChatStreamingSettings) -> Settings:
    """Replace the request-visible chat streaming snapshot after persistence."""
    current_settings = getattr(state, "settings", None)
    if not isinstance(current_settings, Settings):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "chat streaming runtime settings are not initialized")

    next_chat_streaming = RuntimeChatStreamingSettings.model_validate(chat_streaming.model_dump(mode="python"))
    next_settings = current_settings.model_copy(update={"chat_streaming": next_chat_streaming})
    state.settings = next_settings
    return next_settings
