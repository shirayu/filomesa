"""Model load/unload request schemas."""

from pydantic import BaseModel, Field

from filomesa.domain.value_objects.identifiers import WireModelId


class LoadModelRequest(BaseModel):
    """Request schema for loading a model."""

    model_id: WireModelId = Field(description="Public model reference to load")


class UnloadModelRequest(BaseModel):
    """Request schema for unloading a model."""

    model_id: WireModelId = Field(description="Public model reference to unload")
