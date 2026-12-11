"""Statistics models for architecture checker."""

from pydantic import BaseModel, Field

from scripts.packages.architecture_checker.models.enums import LayerType


class DependencyCount(BaseModel):
    """Represents dependency counts to different layers."""

    domain: int = 0
    usecase: int = 0
    infrastructure: int = 0
    presentation: int = 0
    application: int = 0
    external: int = 0
    standard_library: int = 0

    def increment(self, layer: LayerType | str) -> None:
        """Increment the count for a specific layer."""
        layer_name = layer.value if isinstance(layer, LayerType) else layer
        if hasattr(self, layer_name):
            current = getattr(self, layer_name)
            setattr(self, layer_name, current + 1)

    def get_non_zero_counts(self) -> list[str]:
        """Get list of layers with non-zero counts formatted as 'layer(count)'."""
        counts: list[str] = []
        for field_name, field_value in self.model_dump().items():
            if field_value > 0:
                counts.append(f"{field_name}({field_value})")
        return counts


class LayerStatistics(BaseModel):
    """Statistics for a single layer."""

    files: int = 0
    lines_of_code: int = 0
    violations: int = 0
    dependencies: DependencyCount = Field(default_factory=DependencyCount)


class DomainModelStatistics(BaseModel):
    """Statistics for domain model health."""

    total_entities: int = 0
    anemic_entities: int = 0
    healthy_entities: int = 0
