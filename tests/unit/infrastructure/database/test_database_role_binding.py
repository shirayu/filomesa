"""Fail-closed database identity binding tests."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.database_role_binding import bind_database_role
from filomesa.infrastructure.database.runtime_write_contract import DatabaseRoleId


def _identity_result(
    *,
    session_user: str = "runtime_login",
    superuser: bool = False,
    create_role: bool = False,
    replication: bool = False,
    bypass_rls: bool = False,
    create_db: bool = False,
    required_member: bool = True,
    forbidden_member: bool = False,
    owns_public_table: bool = False,
    owns_public_schema: bool = False,
) -> MagicMock:
    result = MagicMock()
    result.one.return_value = (
        session_user,
        superuser,
        create_role,
        replication,
        bypass_rls,
        create_db,
        required_member,
        forbidden_member,
        owns_public_table,
        owns_public_schema,
    )
    return result


def _effective_role_result(role_name: str) -> MagicMock:
    result = MagicMock()
    result.scalar_one.return_value = role_name
    return result


@pytest.mark.asyncio
async def test_runtime_binding_uses_membership_then_sets_and_verifies_effective_role() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.execute.side_effect = (
        _identity_result(),
        MagicMock(),
        _effective_role_result("filomesa_runtime"),
    )

    receipt = await bind_database_role(session, DatabaseRoleId.RUNTIME)

    assert receipt.session_user == "runtime_login"
    assert receipt.current_user == "filomesa_runtime"
    assert receipt.database_role is DatabaseRoleId.RUNTIME
    statements = [str(call.args[0]) for call in session.execute.await_args_list]
    assert "pg_has_role" in statements[0]
    assert statements[1] == "SET LOCAL ROLE filomesa_runtime"
    assert "current_user" in statements[2]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "identity",
    (
        _identity_result(required_member=False),
        _identity_result(forbidden_member=True),
        _identity_result(superuser=True),
        _identity_result(create_role=True),
        _identity_result(replication=True),
        _identity_result(bypass_rls=True),
        _identity_result(create_db=True),
        _identity_result(owns_public_table=True),
        _identity_result(owns_public_schema=True),
    ),
)
async def test_binding_rejects_privileged_or_ambiguous_login_before_set_role(identity: MagicMock) -> None:
    session = AsyncMock(spec=AsyncSession)
    session.execute.return_value = identity

    with pytest.raises(AppException, match="Database login identity is not authorized"):
        await bind_database_role(session, DatabaseRoleId.RUNTIME)

    assert session.execute.await_count == 1


@pytest.mark.asyncio
async def test_binding_rejects_an_effective_role_mismatch() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.execute.side_effect = (
        _identity_result(),
        MagicMock(),
        _effective_role_result("runtime_login"),
    )

    with pytest.raises(AppException, match="effective database role"):
        await bind_database_role(session, DatabaseRoleId.RUNTIME)


@pytest.mark.asyncio
async def test_operator_binding_reverses_required_and_forbidden_membership() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.execute.side_effect = (
        _identity_result(session_user="operator_login"),
        MagicMock(),
        _effective_role_result("filomesa_operator"),
    )

    receipt = await bind_database_role(session, DatabaseRoleId.OPERATOR)

    parameters = session.execute.await_args_list[0].args[1]
    assert parameters == {
        "required_role": "filomesa_operator",
        "forbidden_role": "filomesa_runtime",
    }
    assert receipt.session_user == "operator_login"
    assert receipt.current_user == "filomesa_operator"
    assert receipt.database_role is DatabaseRoleId.OPERATOR
