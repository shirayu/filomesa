"""Image transformation service contract."""

from typing import Protocol

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.media_asset import ImageProperties, MediaVariantKind


class TransformedImageVariant(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: MediaVariantKind
    data: bytes
    content_type: str
    extension: str
    properties: ImageProperties


class ImageTransformerInterface(Protocol):
    async def transform(self, raw_data: bytes) -> tuple[TransformedImageVariant, ...]:
        """Decode once and return safe AVIF variants."""
        ...  # pragma: no cover

    def close(self) -> None:
        """Release worker resources."""
        ...  # pragma: no cover
