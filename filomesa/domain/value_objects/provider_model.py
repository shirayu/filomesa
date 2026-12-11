"""Provider model metadata independent of any provider SDK."""

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.identifiers import ProviderModelId


class ProviderModel(BaseModel):
    """OpenAI-compatible model metadata plus provider supplied extensions."""

    model_config = ConfigDict(extra="allow", frozen=True)

    id: ProviderModelId
    object: str = "model"
    created: int = 0
    owned_by: str = ""
