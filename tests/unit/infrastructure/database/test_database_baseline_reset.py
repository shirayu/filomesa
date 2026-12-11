"""Repository-level checks for the fresh database baseline contract."""

from __future__ import annotations

import re
from pathlib import Path

_LEGACY_REFERENCE_PATTERNS = (
    # regex: justified - detects a word-bounded reference to a retired migration-era symbol name
    re.compile(r"\bschema_" r"migrations\b"),
    # regex: justified - detects a word-bounded reference to a retired migration-era symbol name
    re.compile(r"\bMigration" r"Step\b"),
    # regex: justified - detects a word-bounded reference to a retired migration-era symbol name
    re.compile(r"\brun_" r"migrations\b"),
    # regex: justified - detects a word-bounded reference to a retired migration-era symbol name
    re.compile(r"\brollback_to_" r"version\b"),
)

_SCANNED_ROOTS = ("filomesa", "tests", "docs", "taskfiles")
_CHECKER_PATH = Path("tests/unit/infrastructure/database/test_database_baseline_reset.py")
_IGNORED_DIRS = {".git", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".venv", "__pycache__", "node_modules"}
_SCANNED_SUFFIXES = {".md", ".py", ".toml", ".ts", ".tsx", ".yml", ".yaml"}
_LEGACY_PATH_PATTERNS = (
    # regex: justified - matches a retired migration-era repository path that must not reappear
    re.compile(r"^filomesa/infrastructure/database/migration\.py$"),
    # regex: justified - matches a retired migration-era repository path that must not reappear
    re.compile(r"^filomesa/infrastructure/database/migrations/"),
    # regex: justified - matches a retired migration-era repository path that must not reappear
    re.compile(r"^tests/.*/database/migrations/"),
    # regex: justified - matches a retired migration-era repository path that must not reappear
    re.compile(r"^filomesa/presentation/cli/db/migrate\.py$"),
    # regex: justified - matches a retired migration-era repository path that must not reappear
    re.compile(r"^tests/unit/presentation/cli/test_db_migrate\.py$"),
)


def _repository_source_files() -> list[Path]:
    files: list[Path] = []
    for root_name in _SCANNED_ROOTS:
        for path in Path(root_name).rglob("*"):
            if not path.is_file() or path == _CHECKER_PATH:
                continue
            if _IGNORED_DIRS.intersection(path.parts) or path.suffix not in _SCANNED_SUFFIXES:
                continue
            files.append(path)
    return files


def test_legacy_database_migration_subsystem_is_absent_from_tracked_sources() -> None:
    """Repository source must not retain the removed pre-Alembic migration subsystem.

    Ordered runtime cutover still owns its domain-level MIGRATE vocabulary, including
    `cutover_migrate_entrypoint`. Alembic now owns schema revisions through the distinct
    `database_migrations` tree, `database.migrations` adapter, and explicit `db migrate`
    operator surface; none is legacy residue.
    """
    path_violations = [
        path.as_posix()
        for path in _repository_source_files()
        if any(pattern.search(path.as_posix()) for pattern in _LEGACY_PATH_PATTERNS)
    ]

    content_violations: list[str] = []
    for path in _repository_source_files():
        text = path.read_text(encoding="utf-8")
        for pattern in _LEGACY_REFERENCE_PATTERNS:
            if pattern.search(text):
                content_violations.append(f"{path.as_posix()}: {pattern.pattern}")

    assert path_violations == []
    assert content_violations == []
