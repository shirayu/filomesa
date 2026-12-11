"""Real PostgreSQL acceptance coverage for retained-database migration workflows."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.migration_operations import (
    MigrationApplyRequest,
    apply_database_migration,
    plan_database_migration,
)
from filomesa.infrastructure.database.migrations import ALEMBIC_CONFIG_PATH

_BASELINE = "fixture_root"
_REMOVED_REVISION = "9bcb20b6ecd7"
_FIXTURE_HEAD = "cf95f2676902"
_FIXTURE_SCHEMA_TABLE = "migration_fixture_schema_effect"
_FIXTURE_USER_ID = "00000000-0000-0000-0000-000000000102"
_FIXTURE_USERNAME = "migration_fixture_user"


@pytest.mark.asyncio
async def test_migration_plan_and_apply_use_fixture_revision_path(
    isolated_database_url: str,
    tmp_path: Path,
) -> None:
    config_path = _write_fixture_graph(tmp_path, _insert_fixture_user_operation())
    db_manager = DatabaseManager(isolated_database_url)
    try:
        await _set_database_revision(db_manager, _BASELINE)
        plan = await plan_database_migration(db_manager, config_path=config_path)
        assert plan.current_revision == _BASELINE
        assert plan.target_head == _FIXTURE_HEAD
        assert plan.pending_revisions == (_FIXTURE_HEAD,)

        result = await apply_database_migration(
            db_manager,
            MigrationApplyRequest(confirm_quiesced=True),
            config_path=config_path,
        )
        assert result.previous_revision == _BASELINE
        assert result.applied_revisions == (_FIXTURE_HEAD,)
        assert result.current_revision == _FIXTURE_HEAD

        async with db_manager.engine.connect() as connection:
            assert await connection.scalar(text("SELECT version_num FROM public.alembic_version")) == _FIXTURE_HEAD
            upgrade_state = (
                await connection.execute(
                    text(
                        """
                        SELECT id::text, username, role::text, is_active
                        FROM users
                        WHERE id = CAST(:user_id AS uuid)
                        """
                    ),
                    {"user_id": _FIXTURE_USER_ID},
                )
            ).one()
            assert tuple(upgrade_state) == (
                "00000000-0000-0000-0000-000000000102",
                "migration_fixture_user",
                "USER",
                True,
            )
    finally:
        await db_manager.close()


@pytest.mark.asyncio
async def test_removed_history_revision_is_rejected_as_unknown(isolated_database_url: str) -> None:
    """A database stamped with a pruned pre-root revision cannot be planned or upgraded."""
    db_manager = DatabaseManager(isolated_database_url)
    try:
        await _set_database_revision(db_manager, _REMOVED_REVISION)

        with pytest.raises(AppException) as plan_error:
            await plan_database_migration(db_manager)
        assert plan_error.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED
        assert f"Actual revision: {_REMOVED_REVISION}" in (plan_error.value.message or "")

        with pytest.raises(AppException) as apply_error:
            await apply_database_migration(db_manager, MigrationApplyRequest(confirm_quiesced=True))
        assert apply_error.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED

        async with db_manager.engine.connect() as connection:
            assert await connection.scalar(text("SELECT version_num FROM public.alembic_version")) == _REMOVED_REVISION
    finally:
        await db_manager.close()


@pytest.mark.asyncio
async def test_unknown_revision_is_rejected_before_migration_mutation(
    isolated_database_url: str,
    tmp_path: Path,
) -> None:
    config_path = _write_fixture_graph(tmp_path, _insert_fixture_user_operation())
    db_manager = DatabaseManager(isolated_database_url)
    try:
        await _set_database_revision(db_manager, _BASELINE)
        async with db_manager.engine.begin() as connection:
            await connection.execute(text("UPDATE public.alembic_version SET version_num = 'unknown_fixture_revision'"))

        with pytest.raises(AppException) as plan_error:
            await plan_database_migration(db_manager, config_path=config_path)
        assert plan_error.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED
        assert "Database migration revision is not present in this application's migration graph." in (
            plan_error.value.message or ""
        )
        assert "Actual revision: unknown_fixture_revision" in (plan_error.value.message or "")
        assert "Do not initialize, stamp, or recreate a retained database" in (plan_error.value.message or "")

        with pytest.raises(AppException) as apply_error:
            await apply_database_migration(
                db_manager,
                MigrationApplyRequest(confirm_quiesced=True),
                config_path=config_path,
            )
        assert apply_error.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED

        async with db_manager.engine.connect() as connection:
            assert (
                await connection.scalar(text("SELECT version_num FROM public.alembic_version"))
                == "unknown_fixture_revision"
            )
            assert (
                await connection.scalar(
                    text("SELECT count(*) FROM users WHERE id = CAST(:user_id AS uuid)"),
                    {"user_id": _FIXTURE_USER_ID},
                )
                == 0
            )
    finally:
        await db_manager.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure_kind", ["operation", "post_check"])
async def test_failed_migration_rolls_back_schema_data_and_revision(
    isolated_database_url: str,
    tmp_path: Path,
    failure_kind: str,
) -> None:
    operation = _schema_and_data_fixture_operation()
    if failure_kind == "operation":
        operation += "\n    op.execute(sa.text('SELECT 1 / 0'))"
    config_path = _write_fixture_graph(tmp_path, operation)
    db_manager = DatabaseManager(isolated_database_url)
    try:
        await _set_database_revision(db_manager, _BASELINE)
        with pytest.raises((AppException, DBAPIError)) as exc_info:
            await apply_database_migration(
                db_manager,
                MigrationApplyRequest(confirm_quiesced=True),
                config_path=config_path,
            )
        if failure_kind == "post_check":
            assert isinstance(exc_info.value, AppException)
            assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED
            assert exc_info.value.message is not None
            assert "Post-migration current target verification failed" in exc_info.value.message

        async with db_manager.engine.connect() as connection:
            assert await connection.scalar(text("SELECT version_num FROM public.alembic_version")) == _BASELINE
            assert await connection.scalar(text("SELECT to_regclass('public.migration_fixture_schema_effect')")) is None
            assert (
                await connection.scalar(
                    text("SELECT count(*) FROM users WHERE id = CAST(:user_id AS uuid)"),
                    {"user_id": _FIXTURE_USER_ID},
                )
                == 0
            )
    finally:
        await db_manager.close()


def _write_fixture_graph(tmp_path: Path, operation: str | None) -> Path:
    root = tmp_path / "fixture_graph"
    migrations = root / "database_migrations"
    versions = migrations / "versions"
    versions.mkdir(parents=True)
    (root / "alembic.ini").write_text(ALEMBIC_CONFIG_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    production_migrations = ALEMBIC_CONFIG_PATH.parent / "database_migrations"
    (migrations / "env.py").write_text(
        (production_migrations / "env.py").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (versions / "fixture_root.py").write_text(
        '''"""Fixture-only root revision."""

revision = "fixture_root"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
''',
        encoding="utf-8",
    )
    if operation is None:
        return root / "alembic.ini"
    (versions / "cf95f2676902_fixture.py").write_text(
        f'''"""Fixture-only retained database migration."""

from alembic import op
import sqlalchemy as sa

revision = "{_FIXTURE_HEAD}"
down_revision = "{_BASELINE}"
branch_labels = None
depends_on = None


def upgrade() -> None:
    {operation.strip()}


def downgrade() -> None:
    pass
''',
        encoding="utf-8",
    )
    return root / "alembic.ini"


async def _set_database_revision(db_manager: DatabaseManager, revision: str) -> None:
    async with db_manager.engine.begin() as connection:
        await connection.execute(
            text("UPDATE public.alembic_version SET version_num = :revision"),
            {"revision": revision},
        )


def _schema_and_data_fixture_operation() -> str:
    return f"""
    op.create_table(
        "{_FIXTURE_SCHEMA_TABLE}",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        schema="public",
    )
{_insert_fixture_user_operation()}
    """


def _insert_fixture_user_operation() -> str:
    return f"""
    op.execute(
        sa.text(
            \"\"\"
            INSERT INTO users (
                id, username, email, role, is_active, token_version, created_at
            )
            VALUES (
                CAST('{_FIXTURE_USER_ID}' AS uuid),
                '{_FIXTURE_USERNAME}',
                NULL,
                'USER',
                true,
                0,
                CURRENT_TIMESTAMP
            )
            \"\"\"
        )
    )
    """
