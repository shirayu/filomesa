"""Read-only validation of persisted provider configuration."""

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.infrastructure.database.config_models import ProviderConfig as ProviderConfigModel


def validate_provider_config(config: ProviderConfigModel) -> None:
    """Validate the same provider values consumed by startup registration."""
    ProviderType(config.provider_type)
    ProviderConfig.model_validate(config, from_attributes=True)


__all__ = ["validate_provider_config"]
