"""Provider preset contract values."""

from pydantic import BaseModel, ConfigDict

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.domain.value_objects.provider_type import ProviderType


class ProviderPreset(BaseModel):
    """Provider preset exposed to generated frontend contract artifacts."""

    model_config = ConfigDict(frozen=True)

    provider_type: ProviderType
    display_name_key: str
    base_url: str
    model_management_url: str | None = None
    timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_TIMEOUT


PROVIDER_PRESETS: tuple[ProviderPreset, ...] = (
    ProviderPreset(
        provider_type=ProviderType.OPENAI_COMPATIBLE,
        display_name_key="openaiCompatible",
        base_url="https://api.openai.com/v1",
    ),
    ProviderPreset(
        provider_type=ProviderType.LLAMA_SWAP,
        display_name_key="llamaSwap",
        base_url=SystemConfigDefaults.LLM_PROVIDER_BASE_URL,
        model_management_url=SystemConfigDefaults.LLM_PROVIDER_MODEL_MANAGEMENT_URL,
    ),
    ProviderPreset(
        provider_type=ProviderType.LLAMA_CPP,
        display_name_key="llamaCpp",
        base_url="http://localhost:8080/v1",
    ),
)


__all__ = ["PROVIDER_PRESETS", "ProviderPreset"]
