"""Database migration checker tests."""

from __future__ import annotations

from pathlib import Path

from scripts.packages.database_migration_checker.checker import check_database_migration_contract


def _write_revision_contract(tmp_path: Path, source: str) -> None:
    migrations = tmp_path / "database_migrations"
    versions = migrations / "versions"
    versions.mkdir(parents=True)
    (tmp_path / "alembic.ini").write_text("[alembic]\nscript_location = database_migrations\n", encoding="utf-8")
    (migrations / "env.py").write_text("", encoding="utf-8")
    (versions / "revision.py").write_text(
        f"{source}\nrevision = 'one'\ndown_revision = None\nbranch_labels = None\ndepends_on = None\n",
        encoding="utf-8",
    )


def test_checked_in_database_migration_contract_is_valid() -> None:
    assert check_database_migration_contract(Path.cwd()) == []


def test_revision_importing_current_artifacts_is_rejected(tmp_path: Path) -> None:
    _write_revision_contract(
        tmp_path,
        "from filomesa.infrastructure.database.current_artifacts import install_current_database_artifacts",
    )

    issues = check_database_migration_contract(tmp_path)

    assert any("must not import mutable current provisioning artifacts" in issue for issue in issues)
