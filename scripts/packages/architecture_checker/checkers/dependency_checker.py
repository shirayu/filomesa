"""Dependency rule checker."""

import logging
from pathlib import Path

from scripts.packages.architecture_checker.checkers.base import BaseChecker
from scripts.packages.architecture_checker.models.config import ArchitectureConfig
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.violations import DependencyViolation


class DependencyChecker(BaseChecker):
    """Checker for Clean Architecture dependency rules."""

    def __init__(self, config: ArchitectureConfig):
        """Initialize the dependency checker.

        Args:
            config: Architecture configuration
        """
        super().__init__(config)
        self.violations: list[DependencyViolation] = []
        self.logger = logging.getLogger(__name__)

    def is_violation(self, from_layer: LayerType, to_layer: LayerType) -> bool:
        """Check if importing from one layer to another violates dependency rules.

        Args:
            from_layer: Source layer
            to_layer: Target layer

        Returns:
            True if this is a violation
        """
        if from_layer == LayerType.UNKNOWN or to_layer in [
            LayerType.EXTERNAL,
            LayerType.STANDARD_LIBRARY,
            LayerType.UNKNOWN,
        ]:
            return False

        # Get the layer configuration
        if from_layer not in self.config.layers:
            return False

        layer_config = self.config.layers[from_layer]
        allowed_dependencies = set(layer_config.allowed_dependencies + [LayerType.EXTERNAL, LayerType.STANDARD_LIBRARY])

        # Check if the target layer is allowed
        return to_layer not in allowed_dependencies

    def check_import(
        self, file_path: Path, line_num: int, import_name: str, from_layer: LayerType, to_layer: LayerType
    ) -> None:
        """Check a single import for violations.

        Args:
            file_path: Path to the file being checked
            line_num: Line number of the import
            import_name: Name of the imported module
            from_layer: Source layer
            to_layer: Target layer
        """
        if self.is_violation(from_layer, to_layer):
            violation_type = f"{from_layer.value} -> {to_layer.value}"
            violation = DependencyViolation(
                file_path=file_path,
                line_num=line_num,
                import_statement=import_name,
                violation_type=violation_type,
            )
            self.violations.append(violation)

            self.logger.warning(
                f"Dependency violation in {file_path.relative_to(self.project_root)}:{line_num} "
                f"- {import_name} ({violation_type})"
            )

    def get_violations(self) -> list[DependencyViolation]:
        """Get all dependency violations found.

        Returns:
            List of dependency violations
        """
        return self.violations
