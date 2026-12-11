"""Base classes and utilities for dependency checking."""

import re
from pathlib import Path
from typing import Any, cast

import yaml
from rich.console import Console


class DependencyCheckerBase:
    """Base class for dependency checking."""

    DEFAULT_BROAD_PATTERNS = ["frontend/**/*", "filomesa/**/*"]
    SCRIPT_ENTRYPOINT_DIRS = ("scripts/lint/", "scripts/generate/", "scripts/audit/", "scripts/tools/")
    SCRIPT_IMPLEMENTATION_SUFFIXES = (".py", ".ts", ".js", ".sh")
    # regex: justified - matches a scripts/ implementation file path with a known executable extension
    SCRIPT_PATH_PATTERN = re.compile(r"scripts/[A-Za-z0-9_./-]+\.(?:py|ts|js|sh)")

    def __init__(
        self,
        project_root: Path,
        broad_patterns: list[str] | None = None,
    ) -> None:
        """Initialize checker.

        Args:
            project_root: Project root directory
            broad_patterns: Patterns to flag as overly broad
        """
        self.project_root = project_root
        self.violations: list[str] = []
        self.warnings: list[str] = []
        self.console = Console()
        self.broad_patterns = broad_patterns or self.DEFAULT_BROAD_PATTERNS
        self.task_vars: dict[str, str] = {}
        self.resolved_vars: dict[str, str] = {}
        # regex: justified - matches Taskfile "{{.VarName}}" placeholder syntax for variable resolution
        self._placeholder_pattern = re.compile(r"\{\{\.(\w+)\}\}")

    def load_yaml(self, path: Path) -> dict[str, Any] | None:
        """Load YAML file.

        Args:
            path: Path to YAML file

        Returns:
            Parsed YAML content
        """
        with path.open() as f:
            return yaml.safe_load(f)

    def extract_task_vars(self, taskfile: dict[str, Any]) -> dict[str, str]:
        """Extract string Taskfile variables."""
        vars_section = taskfile.get("vars", {})
        if not isinstance(vars_section, dict):
            return {}
        typed_vars = cast(dict[str, Any], vars_section)
        extracted: dict[str, str] = {}
        for key, value in typed_vars.items():
            if isinstance(value, str):
                extracted[key] = value
        return extracted

    def resolve_task_vars(self, vars_dict: dict[str, str]) -> dict[str, str]:
        """Resolve Taskfile variable placeholders recursively."""
        resolved: dict[str, str] = {}
        resolving: set[str] = set()

        def resolve(name: str) -> str:
            if name in resolved:
                return resolved[name]
            if name in resolving:
                return vars_dict.get(name, "")
            resolving.add(name)
            value = vars_dict.get(name, "")
            resolved_value = value
            for match in self._placeholder_pattern.findall(value):
                if match in vars_dict:
                    replacement = resolve(match)
                    resolved_value = resolved_value.replace(f"{{{{.{match}}}}}", replacement)
            resolving.remove(name)
            resolved[name] = resolved_value
            return resolved_value

        for key in vars_dict:
            resolve(key)
        return resolved

    def resolve_string(self, value: str) -> str:
        """Resolve Taskfile placeholders inside a string."""
        resolved_value = value
        for match in self._placeholder_pattern.findall(value):
            if match in self.resolved_vars:
                resolved_value = resolved_value.replace(f"{{{{.{match}}}}}", self.resolved_vars[match])
        return resolved_value

    def resolve_source_list(self, sources: Any) -> list[str]:
        """Resolve placeholders for all entries in a sources list."""
        if not isinstance(sources, list):
            return []
        resolved_sources: list[str] = []
        typed_sources = cast(list[Any], sources)
        for item in typed_sources:
            if isinstance(item, str):
                resolved_sources.append(self.resolve_string(item))
        return resolved_sources
