"""Model-loading progress event contract for chat streams."""

from enum import StrEnum

from pydantic import BaseModel, Field


class ModelLoadingStreamEventType(StrEnum):
    """Closed vocabulary for chat stream progress events."""

    MODEL_LOADING = "model_loading"


class ModelLoadingStreamEvent(BaseModel):
    """Progress emitted while a provider is loading a model before real output."""

    type: ModelLoadingStreamEventType = ModelLoadingStreamEventType.MODEL_LOADING
    message: str
    queue_position: int | None = Field(default=None, ge=0)
