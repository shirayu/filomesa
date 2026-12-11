"""Test code checker functionality."""

import ast
import logging
from pathlib import Path

from scripts.packages.architecture_checker.checkers.base import BaseChecker
from scripts.packages.architecture_checker.models.config import ArchitectureConfig
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.statistics import LayerStatistics
from scripts.packages.architecture_checker.models.violations import DependencyViolation


class UnitTestLayerChecker:
    """Handles test code file checking logic."""

    def __init__(
        self,
        project_root: Path,
        base_checker: BaseChecker,
        package_name: str,
        logger: logging.Logger,
    ):
        self.project_root = project_root
        self.base_checker = base_checker
        self.package_name = package_name
        self.logger = logger
        self.test_config: ArchitectureConfig | None = None

    def setup_test_config(
        self,
        tests_root: Path,
        domain_name: str = "domain",
        usecase_name: str = "usecase",
        infrastructure_name: str = "infrastructure",
        presentation_name: str = "presentation",
        application_name: str | None = None,
    ) -> dict[LayerType, LayerStatistics]:
        """Setup test architecture configuration."""
        self.test_config = ArchitectureConfig.create_test_architecture(
            tests_root,
            self.package_name,
            domain_name,
            usecase_name,
            infrastructure_name,
            presentation_name,
            application_name,
        )
        return {layer_type: LayerStatistics() for layer_type in self.test_config.layers.keys()}

    def check_test_file(
        self,
        file_path: Path,
        test_layer_stats: dict[LayerType, LayerStatistics],
        test_violations: list[DependencyViolation],
    ) -> None:
        """Check a single test Python file for dependency violations."""
        if not file_path.suffix == ".py" or not self.test_config:
            return

        from_layer = self._get_layer_from_path_for_tests(file_path)
        if from_layer == LayerType.UNKNOWN:
            return

        self._increment_test_stats(from_layer, file_path, test_layer_stats)

        parse_result = self._parse_test_file(file_path)
        if not parse_result:
            return

        _content, tree = parse_result
        imports = self.base_checker.extract_imports_from_ast(tree)
        self._record_test_imports(file_path, from_layer, imports, test_layer_stats, test_violations)

    def _get_layer_from_path_for_tests(self, file_path: Path) -> LayerType:
        """Determine which architecture layer a test file belongs to."""
        if not self.test_config:
            return LayerType.UNKNOWN

        try:
            # Check which layer directory contains this file
            for layer_type, layer_config in self.test_config.layers.items():
                try:
                    file_path.relative_to(layer_config.path)
                    return layer_type
                except ValueError:
                    continue
        except Exception:
            pass

        return LayerType.UNKNOWN

    def _is_test_violation(self, from_layer: LayerType, to_layer: LayerType) -> bool:
        """Check if importing from one layer to another violates test dependency rules."""
        if (
            not self.test_config
            or from_layer == LayerType.UNKNOWN
            or to_layer in [LayerType.EXTERNAL, LayerType.STANDARD_LIBRARY, LayerType.UNKNOWN]
        ):
            return False

        # Get the test layer configuration
        if from_layer not in self.test_config.layers:
            return False

        layer_config = self.test_config.layers[from_layer]
        allowed_dependencies = set(layer_config.allowed_dependencies + [LayerType.EXTERNAL, LayerType.STANDARD_LIBRARY])

        # Check if the target layer is allowed
        return to_layer not in allowed_dependencies

    def _increment_test_stats(
        self, from_layer: LayerType, file_path: Path, test_layer_stats: dict[LayerType, LayerStatistics]
    ) -> None:
        if from_layer not in test_layer_stats:
            return
        test_layer_stats[from_layer].files += 1
        try:
            with open(file_path, encoding="utf-8") as file_handle:
                content = file_handle.read()
            loc = self.base_checker.count_lines_of_code(content)
            test_layer_stats[from_layer].lines_of_code += loc
        except (SyntaxError, UnicodeDecodeError) as exc:
            self.logger.warning(f"Could not parse test file {file_path.relative_to(self.project_root)}: {exc}")

    def _parse_test_file(self, file_path: Path) -> tuple[str, ast.AST] | None:
        try:
            with open(file_path, encoding="utf-8") as f:
                content = f.read()
            return content, ast.parse(content, filename=str(file_path))
        except (SyntaxError, UnicodeDecodeError) as exc:
            self.logger.warning(f"Could not parse test file {file_path.relative_to(self.project_root)}: {exc}")
        except Exception as exc:
            self.logger.error(f"Error processing test file {file_path.relative_to(self.project_root)}: {exc}")
        return None

    def _record_test_imports(
        self,
        file_path: Path,
        from_layer: LayerType,
        imports: list[tuple[int, str]],
        test_layer_stats: dict[LayerType, LayerStatistics],
        test_violations: list[DependencyViolation],
    ) -> None:
        for line_num, import_name in imports:
            to_layer = self.base_checker.get_imported_layer(import_name)
            if from_layer in test_layer_stats:
                test_layer_stats[from_layer].dependencies.increment(to_layer)
            if self._is_test_violation(from_layer, to_layer):
                self._add_test_violation(
                    file_path, from_layer, line_num, import_name, to_layer, test_layer_stats, test_violations
                )

    def _add_test_violation(
        self,
        file_path: Path,
        from_layer: LayerType,
        line_num: int,
        import_name: str,
        to_layer: LayerType,
        test_layer_stats: dict[LayerType, LayerStatistics],
        test_violations: list[DependencyViolation],
    ) -> None:
        violation_type = f"test/{from_layer.value} → {to_layer.value}"
        test_violations.append(
            DependencyViolation(
                file_path=file_path,
                line_num=line_num,
                import_statement=import_name,
                violation_type=violation_type,
            )
        )
        if from_layer in test_layer_stats:
            test_layer_stats[from_layer].violations += 1
        self.logger.warning(
            f"Test dependency violation in {file_path.relative_to(self.project_root)}:{line_num} "
            f"- {import_name} ({violation_type})"
        )

    def validate_test_directory_structure(self) -> list[str]:
        """Validate that all required test directories and subdirectories exist."""
        if not self.test_config:
            return []

        missing_items: list[str] = []

        for _, layer_config in self.test_config.layers.items():
            # Check main test layer directory
            if not layer_config.path.exists():
                missing_items.append(f"Test layer directory: {layer_config.path}")
                continue

            # Check required test subdirectories
            for subdir in layer_config.required_subdirectories:
                subdir_path = layer_config.path / subdir
                if not subdir_path.exists():
                    missing_items.append(f"Required test subdirectory: {subdir_path}")

        return missing_items

    def check_all_test_files(
        self, test_layer_stats: dict[LayerType, LayerStatistics], test_violations: list[DependencyViolation]
    ) -> None:
        """Check all Python test files in the test directories."""
        if not self.test_config:
            return

        all_test_files: list[Path] = []

        for layer_type, layer_config in self.test_config.layers.items():
            if not layer_config.path.exists():
                self.logger.debug(f"Test {layer_type.value} directory does not exist: {layer_config.path}")
                continue

            self.logger.debug(f"Checking test {layer_type.value} layer in {layer_config.path}")
            layer_files: list[Path] = list(layer_config.path.rglob("*.py"))
            all_test_files.extend(layer_files)

        total_test_files = len([f for f in all_test_files if f.name != "__init__.py"])
        self.logger.debug(f"Found {total_test_files} test Python files to check")

        checked_test_files = 0
        for file_path in all_test_files:
            if file_path.name == "__init__.py":
                continue

            self.logger.debug(f"Checking test file: {file_path.relative_to(self.project_root)}")
            self.check_test_file(file_path, test_layer_stats, test_violations)
            checked_test_files += 1

        self.logger.debug(f"Checked {checked_test_files} test files")

        # Log test layer statistics
        if test_layer_stats:
            self.logger.debug("Test layer statistics:")
            for layer_type in sorted(self.test_config.layers.keys(), key=lambda x: x.value):
                stats = test_layer_stats[layer_type]
                self.logger.debug(f"  test/{layer_type.value}: {stats.files} files, {stats.violations} violations")

                # Log dependencies for this test layer
                dep_counts = stats.dependencies.get_non_zero_counts()
                if dep_counts:
                    self.logger.debug(f"    Dependencies: {', '.join(dep_counts)}")
                else:
                    self.logger.debug("    Dependencies: none")
