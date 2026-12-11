"""Base checker with common functionality."""

import ast
from pathlib import Path

from scripts.packages.architecture_checker.models.config import ArchitectureConfig
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.utils.stdlib import is_standard_library_cached


class BaseChecker:
    """Base class for all checkers with common utility methods."""

    def __init__(self, config: ArchitectureConfig):
        """Initialize the base checker.

        Args:
            config: Architecture configuration
        """
        self.config = config
        self.project_root = config.backend_root.parent

    def get_layer_from_path(self, file_path: Path) -> LayerType:
        """Determine which architecture layer a file belongs to.

        Args:
            file_path: Path to the file

        Returns:
            LayerType of the file
        """
        try:
            # Check which layer directory contains this file
            for layer_type, layer_config in self.config.layers.items():
                try:
                    file_path.relative_to(layer_config.path)
                    return layer_type
                except ValueError:
                    continue
        except Exception:
            pass

        return LayerType.UNKNOWN

    def is_backend_import(self, import_name: str) -> bool:
        """Check if an import is from the backend package.

        Args:
            import_name: Import module name

        Returns:
            True if import is from backend package
        """
        return import_name.startswith(f"{self.config.package_name}.")

    def is_standard_library(self, module_name: str) -> bool:
        """Check if a module is part of Python's standard library.

        Args:
            module_name: Module name to check

        Returns:
            True if module is standard library
        """
        return is_standard_library_cached(module_name)

    def count_lines_of_code(self, content: str) -> int:
        """Count lines of code, excluding empty lines and comments.

        Args:
            content: File content

        Returns:
            Number of lines of code
        """
        lines = content.split("\n")
        loc = 0
        for line in lines:
            stripped = line.strip()
            # Skip empty lines and comment-only lines
            if stripped and not stripped.startswith("#"):
                loc += 1
        return loc

    def get_imported_layer(self, import_name: str) -> LayerType:
        """Extract the layer from an import statement.

        Args:
            import_name: Import module name

        Returns:
            LayerType of the imported module
        """
        if self.is_backend_import(import_name):
            parts = import_name.split(".")
            if len(parts) >= 2:
                # Try to match layer name string to LayerType
                layer_name = parts[1]
                for layer_type in LayerType:
                    if layer_type.value == layer_name:
                        return layer_type
            return LayerType.UNKNOWN
        elif self.is_standard_library(import_name):
            return LayerType.STANDARD_LIBRARY
        else:
            return LayerType.EXTERNAL

    def extract_imports_from_ast(self, tree: ast.AST) -> list[tuple[int, str]]:
        """Extract import statements from AST with line numbers.

        Args:
            tree: AST tree

        Returns:
            List of (line_number, import_name) tuples
        """
        imports: list[tuple[int, str]] = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append((node.lineno, alias.name))
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.append((node.lineno, node.module))

        return imports
