"""Provider completion result in an SDK-independent OpenAI-compatible shape."""

from typing import Any

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.identifiers import ProviderModelId


class ChatCompletionResult(BaseModel):
    """Completion data returned to the API after provider-boundary normalization."""

    model_config = ConfigDict(extra="allow", frozen=True)

    id: ProviderModelId
    choices: list[dict[str, Any]]
    created: int
    model: ProviderModelId
    object: str = "chat.completion"
    service_tier: str | None = None
    system_fingerprint: str | None = None
    usage: dict[str, Any] | None = None
