"""Model identifier value object."""

import unicodedata
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationInfo, field_validator, model_validator

from filomesa.domain.value_objects.identifiers import ProviderId, ProviderModelId, WireModelId

# Reserved provider ID for internal use (user cannot specify this)
INTERNAL_DEFAULT_PROVIDER_ID = "__default__"
RESERVED_DEFAULT_PROVIDER_ID = "default"
_VALIDATION_CONTEXT_ADAPTER: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])


class ModelIdentifier(BaseModel):
    """Validated provider/model reference."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider_id: ProviderId
    provider_model_id: ProviderModelId

    @classmethod
    def parse(cls, value: str | WireModelId) -> Self:
        """Parse an external provider/model reference."""
        if "/" in value:
            provider_id, provider_model_id = value.split("/", 1)
        else:
            provider_id = INTERNAL_DEFAULT_PROVIDER_ID
            provider_model_id = value
        return cls.model_validate(
            {"provider_id": provider_id, "provider_model_id": provider_model_id},
            context={"provider_was_explicit": "/" in value},
        )

    @classmethod
    def from_provider_model_id(cls, provider_id: ProviderId, provider_model_id: ProviderModelId) -> Self:
        """Build a reference from an explicit provider and its local model ID."""
        return cls.model_validate(
            {"provider_id": provider_id, "provider_model_id": provider_model_id},
            context={"provider_was_explicit": True},
        )

    @field_validator("provider_id", "provider_model_id")
    @classmethod
    def validate_segment(cls, value: str) -> str:
        """Reject empty, padded, and control-character-bearing segments."""
        if not value:
            raise ValueError("Model reference segments must not be empty")
        if value != value.strip():
            raise ValueError("Model reference segments must not have outer whitespace")
        if any(unicodedata.category(character) == "Cc" for character in value):
            raise ValueError("Model reference segments must not contain control characters")
        return value

    @field_validator("provider_id")
    @classmethod
    def validate_provider_id(cls, value: str) -> str:
        """Keep the provider prefix unambiguous."""
        if "/" in value:
            raise ValueError("Provider ID must not contain '/'")
        if value == RESERVED_DEFAULT_PROVIDER_ID:
            raise ValueError("Provider ID 'default' is reserved")
        return value

    @field_validator("provider_model_id")
    @classmethod
    def validate_provider_model_id(cls, value: str) -> str:
        """Reject the internal sentinel as an external model value."""
        if value == INTERNAL_DEFAULT_PROVIDER_ID:
            raise ValueError("Internal default provider ID is reserved")
        return value

    @model_validator(mode="after")
    def validate_internal_provider_id(self, info: ValidationInfo) -> Self:
        """Allow the internal default provider only for unqualified references."""
        raw_context: Any = info.context
        context = _VALIDATION_CONTEXT_ADAPTER.validate_python(raw_context) if isinstance(raw_context, dict) else {}
        if context.get("provider_was_explicit") and self.provider_id == INTERNAL_DEFAULT_PROVIDER_ID:
            raise ValueError("Internal default provider ID cannot be specified externally")
        return self

    def is_default_provider(self) -> bool:
        """Check if this identifier uses the default provider."""
        return self.provider_id == INTERNAL_DEFAULT_PROVIDER_ID

    def to_wire_value(self) -> WireModelId:
        """Serialize the identifier to its public string representation."""
        if self.is_default_provider():
            return self.provider_model_id
        return f"{self.provider_id}/{self.provider_model_id}"

    def __str__(self) -> str:
        """Reject implicit wire serialization."""
        raise TypeError("Use to_wire_value() to serialize ModelIdentifier")


__all__ = ["INTERNAL_DEFAULT_PROVIDER_ID", "ModelIdentifier", "RESERVED_DEFAULT_PROVIDER_ID"]
