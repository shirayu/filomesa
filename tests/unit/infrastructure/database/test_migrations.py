"""Alembic revision graph and database-head contract tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.migrations import (
    DatabaseMigrationState,
    MigrationHeadStatus,
    MigrationRevisionContract,
    classify_database_migration_state,
    format_migration_head_failure,
    load_migration_revision_contract,
    migration_path_to_head,
    public_database_is_empty,
    stamp_database_head,
)

_ROOT = "d4e5f6a7b8c9"
_PREVIOUS = "e5f6a7b8c9d0"
_HEAD = "f6a7b8c9d0e1"
_REMOVED = "9bcb20b6ecd7"
_OLDER = "20260801_0001"


def test_retained_revision_graph_has_one_loadable_head() -> None:
    contract = load_migration_revision_contract()

    assert contract.head == _HEAD
    assert contract.known_revisions == frozenset({_ROOT, _PREVIOUS, _HEAD})


def test_current_revision_has_an_empty_forward_path() -> None:
    assert migration_path_to_head(_HEAD) == ()


def test_root_revision_has_two_explicit_forward_migrations() -> None:
    assert migration_path_to_head(_ROOT) == (_PREVIOUS, _HEAD)


def test_previous_revision_has_one_forward_step_to_current_head() -> None:
    assert migration_path_to_head(_PREVIOUS) == (_HEAD,)


@pytest.mark.parametrize(
    ("current_revisions", "known_revisions", "expected_status"),
    [
        ((_HEAD,), {_ROOT, _PREVIOUS, _HEAD}, MigrationHeadStatus.CURRENT),
        ((), {_ROOT, _PREVIOUS, _HEAD}, MigrationHeadStatus.UNVERSIONED),
        ((_PREVIOUS,), {_ROOT, _PREVIOUS, _HEAD}, MigrationHeadStatus.KNOWN_OLDER),
        ((_ROOT,), {_ROOT, _PREVIOUS, _HEAD}, MigrationHeadStatus.KNOWN_OLDER),
        ((_OLDER,), {_ROOT, _PREVIOUS, _HEAD, _OLDER}, MigrationHeadStatus.KNOWN_OLDER),
        (("unknown_revision",), {_ROOT, _PREVIOUS, _HEAD}, MigrationHeadStatus.UNKNOWN),
        ((_REMOVED,), {_ROOT, _PREVIOUS, _HEAD}, MigrationHeadStatus.UNKNOWN),
        ((_HEAD, _OLDER), {_ROOT, _PREVIOUS, _HEAD, _OLDER}, MigrationHeadStatus.MULTIPLE),
    ],
)
def test_database_revision_states_use_independent_literal_fixtures(
    current_revisions: tuple[str, ...],
    known_revisions: set[str],
    expected_status: MigrationHeadStatus,
) -> None:
    state = classify_database_migration_state(
        expected_head=_HEAD,
        current_revisions=current_revisions,
        known_revisions=known_revisions,
    )

    assert state.status is expected_status
    assert state.expected_head == _HEAD
    assert state.current_revisions == tuple(sorted(current_revisions))


def test_head_failure_message_is_operator_facing_and_mutation_free() -> None:
    state = classify_database_migration_state(
        expected_head=_HEAD,
        current_revisions=(),
        known_revisions={_ROOT, _PREVIOUS, _HEAD},
    )

    message = format_migration_head_failure(state)

    assert "Status: unversioned" in message
    assert "task db:setup:database" in message
    assert "upgrade" not in message
    assert "stamp" not in message


def test_known_older_head_failure_message_names_upgrade_workflow() -> None:
    state = DatabaseMigrationState(
        status=MigrationHeadStatus.KNOWN_OLDER,
        expected_head=_HEAD,
        current_revisions=(_OLDER,),
    )

    message = format_migration_head_failure(state)

    assert "task db:upgrade -- plan" in message
    assert "task db:upgrade -- apply --confirm-quiesced" in message
    assert "task db:setup:database" not in message


def test_unknown_revision_failure_recommends_matching_image_without_disposable_recreation() -> None:
    actual_revision = "unknown_c4d5e6f7a8b9"
    state = classify_database_migration_state(
        expected_head=_HEAD,
        current_revisions=(actual_revision,),
        known_revisions={_ROOT, _PREVIOUS, _HEAD},
    )

    message = format_migration_head_failure(state)

    assert f"Expected revision: {_HEAD}" in message
    assert f"Actual revision: {actual_revision}" in message
    assert "rebuild the application image" in message
    assert "Do not initialize, stamp, or recreate a retained database" in message
    assert "task db:setup:database" not in message


def test_multiple_revisions_failure_names_all_heads_and_stops_automatic_upgrade() -> None:
    state = classify_database_migration_state(
        expected_head=_HEAD,
        current_revisions=(_HEAD, _OLDER),
        known_revisions={_ROOT, _PREVIOUS, _HEAD, _OLDER},
    )

    message = format_migration_head_failure(state)

    assert "Status: multiple" in message
    assert "Actual revisions:" in message
    assert _HEAD in message
    assert _OLDER in message
    assert "cannot be upgraded automatically" in message


def test_head_failure_message_separates_revision_state_from_remediation() -> None:
    state = DatabaseMigrationState(
        status=MigrationHeadStatus.KNOWN_OLDER,
        expected_head=_HEAD,
        current_revisions=(_OLDER,),
    )

    message = format_migration_head_failure(state)

    assert message.splitlines() == [
        "Database migration revision is not current.",
        "Status: known_older",
        f"Expected revision: {_HEAD}",
        f"Actual revision: {_OLDER}",
        "Next steps:",
        "1. Plan the retained-database upgrade with `task db:upgrade -- plan`.",
        "2. Stop application writers before applying the upgrade:",
        "   `task db:upgrade -- apply --confirm-quiesced`.",
    ]


def test_public_database_empty_check_uses_public_schema() -> None:
    connection = MagicMock()
    inspector = MagicMock()
    inspector.get_table_names.return_value = []

    with patch("filomesa.infrastructure.database.migrations.inspect", return_value=inspector):
        assert public_database_is_empty(connection) is True

    inspector.get_table_names.assert_called_once_with(schema="public")


def test_public_database_empty_check_rejects_any_existing_table() -> None:
    inspector = MagicMock()
    inspector.get_table_names.return_value = ["users"]

    with patch("filomesa.infrastructure.database.migrations.inspect", return_value=inspector):
        assert public_database_is_empty(MagicMock()) is False


def test_stamp_rejects_existing_version_table_without_running_alembic() -> None:
    inspector = MagicMock()
    inspector.has_table.return_value = True

    with (
        patch("filomesa.infrastructure.database.migrations.inspect", return_value=inspector),
        patch("filomesa.infrastructure.database.migrations.command.stamp") as stamp,
    ):
        with pytest.raises(AppException, match="existing Alembic version state"):
            stamp_database_head(MagicMock())

    stamp.assert_not_called()


def test_stamp_records_head_before_granting_runtime_read_only_access() -> None:
    connection = MagicMock()
    inspector = MagicMock()
    inspector.has_table.return_value = False

    with (
        patch("filomesa.infrastructure.database.migrations.inspect", return_value=inspector),
        patch("filomesa.infrastructure.database.migrations.command.stamp") as stamp,
    ):
        stamp_database_head(connection)

    stamp.assert_called_once()
    statements = [str(call.args[0]) for call in connection.execute.call_args_list]
    assert statements == [
        "REVOKE ALL ON TABLE public.alembic_version FROM PUBLIC, filomesa_runtime",
        "GRANT SELECT ON TABLE public.alembic_version TO filomesa_runtime",
    ]


@pytest.mark.asyncio
async def test_runtime_head_check_binds_runtime_role_before_reading() -> None:
    from filomesa.infrastructure.database.migrations import check_runtime_database_migration_head

    db_manager = MagicMock()
    session = AsyncMock()
    session.__aenter__.return_value = session
    connection = AsyncMock()
    connection.run_sync.return_value = classify_database_migration_state(
        expected_head=_HEAD,
        current_revisions=(_HEAD,),
        known_revisions={_HEAD},
    )
    session.connection.return_value = connection

    with (
        patch("filomesa.infrastructure.database.migrations.AsyncSession", return_value=session),
        patch(
            "filomesa.infrastructure.database.migrations.bind_database_role",
            new=AsyncMock(),
        ) as bind_role,
    ):
        result = await check_runtime_database_migration_head(db_manager)

    assert result.status is MigrationHeadStatus.CURRENT
    bind_role.assert_awaited_once()
    connection.run_sync.assert_awaited_once()


@pytest.mark.asyncio
async def test_head_check_reads_through_the_existing_connection_without_rebinding_a_role() -> None:
    """The provisioning-authority check must not bind the runtime capability role."""
    from filomesa.infrastructure.database.migrations import check_database_migration_head

    expected = classify_database_migration_state(
        expected_head=_HEAD,
        current_revisions=(_HEAD,),
        known_revisions={_HEAD},
    )
    connection = AsyncMock()
    connection.run_sync.return_value = expected
    db_manager = MagicMock()
    db_manager.engine.connect.return_value.__aenter__.return_value = connection

    with patch(
        "filomesa.infrastructure.database.migrations.bind_database_role",
        new=AsyncMock(),
    ) as bind_role:
        result = await check_database_migration_head(db_manager)

    assert result is expected
    bind_role.assert_not_awaited()
    connection.run_sync.assert_awaited_once()


def test_revision_contract_rejects_a_multi_head_graph() -> None:
    """A branched graph has no single upgrade target and must not load."""
    script = MagicMock()
    script.get_heads.return_value = (_HEAD, "cf95f2676902")

    with (
        patch(
            "filomesa.infrastructure.database.migrations.ScriptDirectory.from_config",
            return_value=script,
        ),
        pytest.raises(AppException) as exc_info,
    ):
        load_migration_revision_contract()

    assert "one Alembic head" in (exc_info.value.message or "")
    script.walk_revisions.assert_not_called()


def test_forward_path_rejects_a_revision_outside_the_graph() -> None:
    with pytest.raises(AppException) as exc_info:
        migration_path_to_head("deadbeefcafe")

    assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED
    assert "not present in the Alembic graph" in (exc_info.value.message or "")


def test_forward_path_rejects_a_graph_whose_ancestry_never_reaches_the_database_revision() -> None:
    """Walking off the root must fail rather than report a bogus empty path."""
    contract = MigrationRevisionContract(head=_HEAD, known_revisions=frozenset({_HEAD, _OLDER}))
    root_revision = MagicMock()
    root_revision.revision = _HEAD
    root_revision.down_revision = None
    script = MagicMock()
    script.get_revision.return_value = root_revision

    with (
        patch(
            "filomesa.infrastructure.database.migrations.load_migration_revision_contract",
            return_value=contract,
        ),
        patch(
            "filomesa.infrastructure.database.migrations.ScriptDirectory.from_config",
            return_value=script,
        ),
        pytest.raises(AppException) as exc_info,
    ):
        migration_path_to_head(_OLDER)

    assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED
    assert "No sole Alembic path" in (exc_info.value.message or "")


def test_forward_path_rejects_a_cyclic_revision_graph() -> None:
    contract = MigrationRevisionContract(head=_HEAD, known_revisions=frozenset({_HEAD, _OLDER}))
    looping_revision = MagicMock()
    looping_revision.revision = _HEAD
    looping_revision.down_revision = _HEAD
    script = MagicMock()
    script.get_revision.return_value = looping_revision

    with (
        patch(
            "filomesa.infrastructure.database.migrations.load_migration_revision_contract",
            return_value=contract,
        ),
        patch(
            "filomesa.infrastructure.database.migrations.ScriptDirectory.from_config",
            return_value=script,
        ),
        pytest.raises(AppException) as exc_info,
    ):
        migration_path_to_head(_OLDER)

    assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED
    assert "cycle" in (exc_info.value.message or "")
