"""Configuration models for architecture checker."""

from fnmatch import fnmatch
from pathlib import Path

from pydantic import BaseModel, Field

from scripts.packages.architecture_checker.models.enums import LayerType


class AggregateConfig(BaseModel):
    """Configuration for DDD aggregates.

    Defines aggregate roots and their child entities to enforce
    aggregate consistency rules.
    """

    aggregates: dict[str, list[str]]
    """Mapping of aggregate root entity name to list of child entity names.

    Example:
        {
            "ChatSession": ["ChatMessage"],
            "User": ["ApiKey"]
        }
    """

    def is_child_entity(self, entity_name: str) -> bool:
        """Check if an entity is a child entity in any aggregate."""
        for children in self.aggregates.values():
            if entity_name in children:
                return True
        return False

    def get_aggregate_root(self, child_entity: str) -> str | None:
        """Get the aggregate root for a child entity."""
        for root, children in self.aggregates.items():
            if child_entity in children:
                return root
        return None


class LayerConfig(BaseModel):
    """Configuration for a single layer."""

    name: LayerType
    directory_name: str
    path: Path
    allowed_dependencies: list[LayerType] = []
    required_subdirectories: list[str] = []

    @property
    def is_valid_dependency(self) -> set[LayerType]:
        """Get set of allowed dependency targets."""
        return set(self.allowed_dependencies + [LayerType.EXTERNAL, LayerType.STANDARD_LIBRARY])


class ArchitectureConfig(BaseModel):
    """Complete architecture configuration."""

    backend_root: Path
    package_name: str
    layers: dict[LayerType, LayerConfig]

    @classmethod
    def create_clean_architecture(
        cls,
        backend_root: Path,
        package_name: str,
        domain_name: str = "domain",
        usecase_name: str = "usecase",
        infrastructure_name: str = "infrastructure",
        presentation_name: str = "presentation",
        application_name: str | None = None,
    ) -> ArchitectureConfig:
        """Create a standard Clean Architecture configuration."""
        layers = {
            LayerType.DOMAIN: LayerConfig(
                name=LayerType.DOMAIN,
                directory_name=domain_name,
                path=backend_root / domain_name,
                allowed_dependencies=[LayerType.DOMAIN],  # Only self-references allowed
                required_subdirectories=["entities", "repositories", "errors"],
            ),
            LayerType.USECASE: LayerConfig(
                name=LayerType.USECASE,
                directory_name=usecase_name,
                path=backend_root / usecase_name,
                allowed_dependencies=[LayerType.DOMAIN, LayerType.USECASE],
                required_subdirectories=[],
            ),
            LayerType.INFRASTRUCTURE: LayerConfig(
                name=LayerType.INFRASTRUCTURE,
                directory_name=infrastructure_name,
                path=backend_root / infrastructure_name,
                allowed_dependencies=[LayerType.DOMAIN, LayerType.INFRASTRUCTURE],
                required_subdirectories=["repositories"],
            ),
            LayerType.PRESENTATION: LayerConfig(
                name=LayerType.PRESENTATION,
                directory_name=presentation_name,
                path=backend_root / presentation_name,
                allowed_dependencies=[
                    LayerType.DOMAIN,
                    LayerType.USECASE,
                    LayerType.INFRASTRUCTURE,
                    LayerType.PRESENTATION,
                ],
                required_subdirectories=["api", "schemas"],
            ),
        }

        if application_name:
            layers[LayerType.APPLICATION] = LayerConfig(
                name=LayerType.APPLICATION,
                directory_name=application_name,
                path=backend_root / application_name,
                allowed_dependencies=[LayerType.DOMAIN, LayerType.USECASE, LayerType.APPLICATION],
                required_subdirectories=[],
            )

        return cls(backend_root=backend_root, package_name=package_name, layers=layers)

    @classmethod
    def create_test_architecture(
        cls,
        tests_root: Path,
        package_name: str,
        domain_name: str = "domain",
        usecase_name: str = "usecase",
        infrastructure_name: str = "infrastructure",
        presentation_name: str = "presentation",
        application_name: str | None = None,
    ) -> ArchitectureConfig:
        """Create a test architecture configuration with relaxed rules."""
        # Test directories have relaxed dependency rules since they need to test all layers
        allowed_test_deps = [
            LayerType.DOMAIN,
            LayerType.USECASE,
            LayerType.INFRASTRUCTURE,
            LayerType.PRESENTATION,
        ]
        if application_name:
            allowed_test_deps.append(LayerType.APPLICATION)

        layers = {
            LayerType.DOMAIN: LayerConfig(
                name=LayerType.DOMAIN,
                directory_name=f"unit/{domain_name}",
                path=tests_root / "unit" / domain_name,
                allowed_dependencies=allowed_test_deps,
                required_subdirectories=[],
            ),
            LayerType.USECASE: LayerConfig(
                name=LayerType.USECASE,
                directory_name=f"unit/{usecase_name}",
                path=tests_root / "unit" / usecase_name,
                allowed_dependencies=allowed_test_deps,
                required_subdirectories=[],
            ),
            LayerType.INFRASTRUCTURE: LayerConfig(
                name=LayerType.INFRASTRUCTURE,
                directory_name=f"unit/{infrastructure_name}",
                path=tests_root / "unit" / infrastructure_name,
                allowed_dependencies=allowed_test_deps,
                required_subdirectories=[],
            ),
            LayerType.PRESENTATION: LayerConfig(
                name=LayerType.PRESENTATION,
                directory_name=f"unit/{presentation_name}",
                path=tests_root / "unit" / presentation_name,
                allowed_dependencies=allowed_test_deps,
                required_subdirectories=[],
            ),
        }

        if application_name:
            layers[LayerType.APPLICATION] = LayerConfig(
                name=LayerType.APPLICATION,
                directory_name=f"unit/{application_name}",
                path=tests_root / "unit" / application_name,
                allowed_dependencies=allowed_test_deps,
                required_subdirectories=[],
            )

        return cls(backend_root=tests_root, package_name=package_name, layers=layers)


class ExceptionRuleConfig(BaseModel):
    """Configuration for allowed exception usage in raise checker."""

    allowed_exceptions: list[str] = Field(default_factory=list)
    """List of exception class names that are allowed by this rule."""

    locations: list[str] = Field(default_factory=list)
    """Glob patterns where this rule applies."""

    contexts: list[str] | None = None
    """Optional execution contexts that must match (e.g., pydantic_validator)."""

    reason: str | None = None
    """Human-friendly description of why this rule exists."""

    def matches(self, exception_type: str, file_path: Path, context: str | None) -> bool:
        """Determine whether this rule matches the given raise statement."""

        if exception_type not in self.allowed_exceptions:
            return False

        file_str = file_path.as_posix()
        if not any(fnmatch(file_str, pattern) for pattern in self.locations):
            return False

        if self.contexts is None:
            return True

        if context is None:
            return False

        return context in self.contexts


class RaiseCheckerConfig(BaseModel):
    """Configuration container for raise exception checker."""

    rules: list[ExceptionRuleConfig] = Field(default_factory=list)  # pyright: ignore[reportUnknownVariableType] # Pydantic Field with default_factory confuses Pyright's type inference
    """List of exception allowance rules."""

    enforce_app_exception: bool = True
    """Whether to enforce AppException usage when no rule matches."""

    def is_exception_allowed(
        self,
        exception_type: str,
        file_path: Path,
        context: str | None = None,
    ) -> tuple[bool, str | None]:
        """Check whether the given exception usage is allowed."""

        for rule in self.rules:
            if rule.matches(exception_type, file_path, context):
                return True, rule.reason

        return False, None
