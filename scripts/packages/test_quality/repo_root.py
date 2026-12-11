"""Shared repository-root resolution for `test_quality` checkers.

Mirrors the `_repo_root()` convention already used by
`scripts/lint/py/providers/check_raw_provider_async_for.py`: derive the repository root from
this file's own location under `scripts/`, so every checker resolves the same root regardless
of the caller's current working directory.
"""

from __future__ import annotations

from pathlib import Path


def repo_root() -> Path:
    """Return the repository root, derived from this file's location under `scripts/`."""
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])
