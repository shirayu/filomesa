"""Real PostgreSQL coverage for ordered cutover durable-state backfill."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlmodel import SQLModel

import filomesa.infrastructure.database.models  # pyright: ignore[reportUnusedImport] # noqa: F401
from filomesa.infrastructure.database.current_artifacts import (
    legacy_graph_validation_sql,
    settlement_backfill_sql,
)
from tests.runtime_write_ownership_fixture import (
    MigrationScenarioExpectation,
    load_runtime_write_ownership_fixture,
)

CONTROL_TABLE_DROP_STATEMENTS = (
    "DROP TABLE IF EXISTS runtime_preflight_artifacts CASCADE",
    "DROP TABLE IF EXISTS runtime_cutovers CASCADE",
    "DROP TABLE IF EXISTS durable_chat_actions CASCADE",
    "DROP TABLE IF EXISTS chat_session_settlements CASCADE",
    "DROP TABLE IF EXISTS runtime_write_epochs CASCADE",
)


def _apply_current_backfill_artifacts(conn: Any) -> None:
    conn.execute(text(legacy_graph_validation_sql()))
    SQLModel.metadata.create_all(conn)
    conn.execute(text(settlement_backfill_sql()))


async def _execute_script(
    connection: AsyncConnection,
    script: str,
    parameters: dict[str, Any],
) -> None:
    for statement in script.split(";"):
        if statement.strip():
            await connection.execute(text(statement), parameters)


async def _prepare_legacy_schema(connection: AsyncConnection) -> tuple[uuid.UUID, uuid.UUID]:
    for statement in CONTROL_TABLE_DROP_STATEMENTS:
        await connection.execute(text(statement))
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    await connection.execute(
        text(
            """
            INSERT INTO users (
                id, username, email, role, is_active,
                token_version, created_at
            )
            VALUES (:user_id, :username, :email, 'USER', true, 0, now())
            """
        ),
        {
            "user_id": user_id,
            "username": f"user-{user_id}",
            "email": f"{user_id}@example.com",
        },
    )
    await connection.execute(
        text(
            """
            INSERT INTO chat_sessions (
                id, user_id, title, created_at, last_activity, revision
            )
            VALUES (:session_id, :user_id, 'legacy', :created_at, :created_at, 7)
            """
        ),
        {
            "session_id": session_id,
            "user_id": user_id,
            "created_at": datetime.now(UTC),
        },
    )
    return user_id, session_id


async def _insert_message(
    connection: AsyncConnection,
    *,
    message_id: uuid.UUID,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
    parent_id: uuid.UUID | None,
    created_at: datetime,
) -> None:
    await connection.execute(
        text(
            """
            INSERT INTO chat_messages (
                id, session_id, user_id, role, parts, text_content,
                parent_chat_message_id, created_at
            )
            VALUES (
                :message_id, :session_id, :user_id, 'USER', '[]'::jsonb, '',
                :parent_id, :created_at
            )
            """
        ),
        {
            "message_id": message_id,
            "session_id": session_id,
            "user_id": user_id,
            "parent_id": parent_id,
            "created_at": created_at,
        },
    )


class ValidGraphSetup(BaseModel):
    model_config = ConfigDict(frozen=True)

    session_id: uuid.UUID
    initial_revision: int
    maximum_leaf_id: uuid.UUID | None


class InvalidGraphSetup(BaseModel):
    model_config = ConfigDict(frozen=True)

    expected_error: str
    sql: str


OWNERSHIP_FIXTURE = load_runtime_write_ownership_fixture()
VALID_MIGRATION_SCENARIOS = tuple(scenario for scenario in OWNERSHIP_FIXTURE.migration_scenarios if scenario.valid)
INVALID_MIGRATION_SCENARIOS = tuple(
    scenario for scenario in OWNERSHIP_FIXTURE.migration_scenarios if not scenario.valid
)
VALID_SCENARIO_SETUP_IDS = frozenset(("empty-graph", "branched-timestamp-tie"))


async def _setup_valid_scenario(
    connection: AsyncConnection,
    scenario_id: str,
) -> ValidGraphSetup:
    user_id, session_id = await _prepare_legacy_schema(connection)
    if scenario_id == "empty-graph":
        return ValidGraphSetup(
            session_id=session_id,
            initial_revision=7,
            maximum_leaf_id=None,
        )
    if scenario_id == "branched-timestamp-tie":
        parent_id = uuid.uuid4()
        leaf_ids = sorted((uuid.uuid4(), uuid.uuid4()))
        tied_at = datetime.now(UTC)
        await _insert_message(
            connection,
            message_id=parent_id,
            session_id=session_id,
            user_id=user_id,
            parent_id=None,
            created_at=tied_at,
        )
        for leaf_id in leaf_ids:
            await _insert_message(
                connection,
                message_id=leaf_id,
                session_id=session_id,
                user_id=user_id,
                parent_id=parent_id,
                created_at=tied_at,
            )
        return ValidGraphSetup(
            session_id=session_id,
            initial_revision=7,
            maximum_leaf_id=leaf_ids[-1],
        )
    raise AssertionError(f"Unregistered valid migration scenario: {scenario_id}")


INVALID_GRAPH_SETUPS = {
    "missing-parent": InvalidGraphSetup(
        expected_error="missing parent",
        sql="""
        SET LOCAL session_replication_role = replica;
        INSERT INTO chat_messages (
            id, session_id, user_id, role, parts, text_content,
            parent_chat_message_id, created_at
        )
        VALUES (
            gen_random_uuid(), :session_id, :user_id, 'USER', '[]'::jsonb, '',
            gen_random_uuid(), now()
        );
        SET LOCAL session_replication_role = origin;
        """,
    ),
    "cross-session-parent": InvalidGraphSetup(
        expected_error="cross-session parent",
        sql="""
        INSERT INTO chat_sessions (
            id, user_id, title, created_at, last_activity, revision
        )
        VALUES (:other_session_id, :user_id, 'other', now(), now(), 1);
        INSERT INTO chat_messages (
            id, session_id, user_id, role, parts, text_content, created_at
        )
        VALUES
            (:parent_id, :session_id, :user_id, 'USER', '[]'::jsonb, '', now()),
            (:child_id, :session_id, :user_id, 'USER', '[]'::jsonb, '', now());
        INSERT INTO chat_messages (
            id, session_id, user_id, role, parts, text_content,
            parent_chat_message_id, created_at
        )
        VALUES (
            gen_random_uuid(), :other_session_id, :user_id, 'USER', '[]'::jsonb, '',
            :parent_id, now()
        );
        """,
    ),
    "cycle": InvalidGraphSetup(
        expected_error="cycle",
        sql="""
        SET LOCAL session_replication_role = replica;
        INSERT INTO chat_messages (
            id, session_id, user_id, role, parts, text_content,
            parent_chat_message_id, created_at
        )
        VALUES
            (:parent_id, :session_id, :user_id, 'USER', '[]'::jsonb, '', :child_id, now()),
            (:child_id, :session_id, :user_id, 'USER', '[]'::jsonb, '', :parent_id, now()),
            (gen_random_uuid(), :session_id, :user_id, 'USER', '[]'::jsonb, '', NULL, now());
        SET LOCAL session_replication_role = origin;
        """,
    ),
    "leafless": InvalidGraphSetup(
        expected_error="session without a leaf",
        sql="""
        INSERT INTO chat_sessions (
            id, user_id, title, created_at, last_activity, revision
        )
        VALUES (:other_session_id, :user_id, 'other', now(), now(), 1);
        INSERT INTO chat_messages (
            id, session_id, user_id, role, parts, text_content, created_at
        )
        VALUES (:parent_id, :session_id, :user_id, 'USER', '[]'::jsonb, '', now());
        INSERT INTO chat_messages (
            id, session_id, user_id, role, parts, text_content,
            parent_chat_message_id, created_at
        )
        VALUES (
            :child_id, :other_session_id, :user_id, 'USER', '[]'::jsonb, '',
            :parent_id, now()
        );
        """,
    ),
    "duplicate-identity": InvalidGraphSetup(
        expected_error="duplicate message identities",
        sql="""
        ALTER TABLE chat_messages DROP CONSTRAINT chat_messages_pkey CASCADE;
        INSERT INTO chat_messages (
            id, session_id, user_id, role, parts, text_content, created_at
        )
        VALUES
            (:parent_id, :session_id, :user_id, 'USER', '[]'::jsonb, '', now()),
            (:parent_id, :session_id, :user_id, 'USER', '[]'::jsonb, '', now());
        """,
    ),
    "invalid-utc": InvalidGraphSetup(
        expected_error="invalid UTC timestamp contract",
        sql="""
        ALTER TABLE chat_messages
        ALTER COLUMN created_at TYPE timestamp without time zone
        USING created_at AT TIME ZONE 'UTC';
        """,
    ),
}


def test_migration_scenario_registry_exactly_matches_the_independent_fixture() -> None:
    fixture_scenario_ids = {scenario.scenario_id for scenario in OWNERSHIP_FIXTURE.migration_scenarios}
    registered_scenario_ids = VALID_SCENARIO_SETUP_IDS | INVALID_GRAPH_SETUPS.keys()

    assert registered_scenario_ids == fixture_scenario_ids


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario",
    VALID_MIGRATION_SCENARIOS,
    ids=lambda scenario: scenario.scenario_id,
)
async def test_valid_legacy_migration_matches_fixture_receipt(
    empty_database_url: str,
    scenario: MigrationScenarioExpectation,
) -> None:
    engine = create_async_engine(empty_database_url)
    try:
        async with engine.begin() as connection:
            setup = await _setup_valid_scenario(connection, scenario.scenario_id)
            await connection.run_sync(_apply_current_backfill_artifacts)
            settlement = (
                (
                    await connection.execute(
                        text(
                            """
                        SELECT selection_kind, selected_message_id, settled_revision,
                               settlement_generation
                        FROM chat_session_settlements
                        WHERE session_id = :session_id
                        """
                        ),
                        {"session_id": setup.session_id},
                    )
                )
                .mappings()
                .one()
            )
            revision = int(
                (
                    await connection.execute(
                        text("SELECT revision FROM chat_sessions WHERE id = :session_id"),
                        {"session_id": setup.session_id},
                    )
                ).scalar_one()
            )

        selected_message_id = settlement["selected_message_id"]
        if selected_message_id is None:
            actual_selection = "empty"
        elif selected_message_id == setup.maximum_leaf_id:
            actual_selection = "max-created-at-then-message-id"
        else:
            actual_selection = "unexpected-selected-message"

        assert actual_selection == scenario.expected_selection
        assert revision - setup.initial_revision == scenario.expected_revision_delta
        assert settlement["settled_revision"] == revision
        assert settlement["settlement_generation"] == scenario.expected_settlement_generation
    finally:
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario",
    INVALID_MIGRATION_SCENARIOS,
    ids=lambda scenario: scenario.scenario_id,
)
async def test_invalid_legacy_migration_matches_fixture_rollback_receipt(
    empty_database_url: str,
    scenario: MigrationScenarioExpectation,
) -> None:
    engine = create_async_engine(empty_database_url)
    try:
        setup = INVALID_GRAPH_SETUPS[scenario.scenario_id]
        async with engine.begin() as setup_connection:
            user_id, session_id = await _prepare_legacy_schema(setup_connection)
            await _execute_script(
                setup_connection,
                setup.sql,
                {
                    "user_id": user_id,
                    "session_id": session_id,
                    "other_session_id": uuid.uuid4(),
                    "parent_id": uuid.uuid4(),
                    "child_id": uuid.uuid4(),
                },
            )

        async with engine.connect() as migration_connection:
            transaction = await migration_connection.begin()
            with pytest.raises(DBAPIError, match=setup.expected_error):
                await migration_connection.run_sync(_apply_current_backfill_artifacts)
            await transaction.rollback()

        async with engine.connect() as verifier:
            control_table = await verifier.scalar(text("SELECT to_regclass('public.runtime_write_epochs')"))
            trigger_count = await verifier.scalar(
                text(
                    """
                    SELECT count(*) FROM pg_trigger
                    WHERE NOT tgisinternal AND tgname LIKE 'trg_runtime_epoch_%'
                    """
                )
            )
        actual_effect = "full-rollback" if control_table is None and trigger_count == 0 else "partial-migration"
        assert actual_effect == scenario.expected_effect
    finally:
        await engine.dispose()
