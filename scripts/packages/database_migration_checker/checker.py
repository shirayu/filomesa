"""Static checks for the Alembic graph and immutable revision boundary."""

from __future__ import annotations

import ast
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

_FORBIDDEN_IMPORT_PREFIXES = (
    "filomesa.infrastructure.database.current_artifacts",
    "filomesa.infrastructure.database.current_backfill_artifacts",
    "filomesa.infrastructure.database.current_cutover_artifacts",
    "filomesa.infrastructure.database.current_runtime_epoch_artifacts",
)


def check_database_migration_contract(root: Path) -> list[str]:
    """Return graph, baseline, and revision-source contract issues."""
    config_path = root / "alembic.ini"
    versions_dir = root / "database_migrations" / "versions"
    if not config_path.is_file():
        return [f"{config_path}: missing Alembic configuration"]
    if not versions_dir.is_dir():
        return [f"{versions_dir}: missing Alembic versions directory"]

    config = Config(str(config_path))
    config.set_main_option("script_location", str(root / "database_migrations"))
    try:
        script = ScriptDirectory.from_config(config)
        heads = tuple(script.get_heads())
        revisions = tuple(script.walk_revisions())
    except Exception as error:
        return [f"{versions_dir}: Alembic revision graph cannot be loaded: {error}"]

    issues: list[str] = []
    if len(heads) != 1:
        issues.append(f"{versions_dir}: expected exactly one head, found {len(heads)}")
    if not revisions:
        issues.append(f"{versions_dir}: expected at least one revision")
    for path in sorted(versions_dir.glob("*.py")):
        issues.extend(_check_revision_source(path))
    return issues


def _check_revision_source(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    issues: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        for module in _imported_modules(node):
            if module.startswith(_FORBIDDEN_IMPORT_PREFIXES):
                issues.append(f"{path}:{node.lineno}: revisions must not import mutable current provisioning artifacts")
    return issues


def _imported_modules(node: ast.AST) -> tuple[str, ...]:
    if isinstance(node, ast.Import):
        return tuple(alias.name for alias in node.names)
    if isinstance(node, ast.ImportFrom) and node.module is not None:
        return (node.module,)
    return ()
