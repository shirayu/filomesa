"""Provider-neutral model status stream snapshot."""

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import ProviderModelId


class ModelLoadingStatus(BaseModel):
    """One provider-local model that is starting, with optional upstream telemetry.

    ``progress_fraction`` is the upstream loaded fraction (0..1) and is None when
    unknown. ``message`` is None when the upstream supplied no usable text.
    """

    model_config = ConfigDict(frozen=True)

    provider_model_id: ProviderModelId
    progress_fraction: float | None = None
    message: str | None = None


class ModelStatusSnapshot(BaseModel):
    """One provider update: ready model IDs, startup state, and a catalog refresh obligation.

    ``catalog_refresh_required`` is an obligation to refetch the model list, not
    proof that the catalog changed. A transport failure or runtime-only update
    never sets it.

    ``loading_models`` of None means "retain this provider's prior loading state"
    (transport failure); an empty list is an accepted snapshot with nothing starting.

    ``paused_model_ids`` lists the provider-local models whose inference the upstream
    currently rejects because it is paused. It is empty when the upstream is not
    paused or when that is unknown (transport failure); a stale paused value is
    never retained.
    """

    model_config = ConfigDict(frozen=True)

    ready_model_ids: list[ProviderModelId] = Field(default_factory=list)
    loading_models: list[ModelLoadingStatus] | None = None
    paused_model_ids: list[ProviderModelId] = Field(default_factory=list)
    catalog_refresh_required: bool = False
