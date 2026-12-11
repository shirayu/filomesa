"""Utility functions for file checking."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def is_repository_path(file_path: Path) -> bool:
    """Check if a file path is a repository path."""
    return "repositories" in str(file_path)


def is_domain_entity(file_path: Path) -> bool:
    """Check if a file path is a domain entity path."""
    return "entities" in str(file_path)


def is_python_file(file_path: Path) -> bool:
    """Check if a file is a Python file."""
    return file_path.suffix == ".py"


def extend_unique(existing: list[Any], new_items: list[Any]) -> None:
    """Extend a list with new items, avoiding duplicates."""
    for violation in new_items:
        if violation not in existing:
            existing.append(violation)
