"""Independent contract coverage for runtime-write ownership."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.runtime_write_contract import (
    CONTROL_TABLES,
    DATABASE_ROLE_IDENTITY_REGISTRATIONS,
    OPERATOR_COMMAND_REGISTRATIONS,
    PROTECTED_TABLE_OPERATIONS,
    RUNTIME_COMMAND_REGISTRATIONS,
    DatabaseRoleId,
    DatabaseRoleIdentityRegistration,
    RuntimeCommandRegistration,
    RuntimeWriteCommandId,
    RuntimeWriteEpochMaterial,
    RuntimeWriteIssuerId,
    RuntimeWriteOwnerProof,
    database_role_identity,
    generate_runtime_write_epoch,
    runtime_command_registration,
    runtime_write_epoch_from_token,
)
from filomesa.infrastructure.database.unit_of_work import (
    OperatorUnitOfWork,
    RuntimeWriteUnitOfWork,
    RuntimeWriteUnitOfWorkIssuer,
    _RuntimeWriteGrant,
)
from tests.runtime_write_ownership_fixture import (
    RUNTIME_WRITE_OWNERSHIP_FIXTURE_PATH,
    RuntimeWriteOwnershipFixture,
    load_runtime_write_ownership_fixture,
)


def _fixture() -> RuntimeWriteOwnershipFixture:
    return load_runtime_write_ownership_fixture()


def _fixture_payload() -> dict[str, Any]:
    payload: Any = json.loads(RUNTIME_WRITE_OWNERSHIP_FIXTURE_PATH.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return cast(dict[str, Any], payload)


@pytest.mark.parametrize(
    "section",
    (
        None,
        "protected_operations",
        "runtime_commands",
        "operator_commands",
        "database_identities",
        "role_matrix",
        "epoch_token",
        "valid_migration_scenario",
        "invalid_migration_scenario",
    ),
)
def test_runtime_write_fixture_rejects_unknown_contract_fields(section: str | None) -> None:
    payload = _fixture_payload()
    if section is None:
        target = payload
    elif section == "epoch_token":
        target = payload[section]
    elif section == "valid_migration_scenario":
        target = next(row for row in payload["migration_scenarios"] if row["valid"])
    elif section == "invalid_migration_scenario":
        target = next(row for row in payload["migration_scenarios"] if not row["valid"])
    else:
        target = payload[section][0]
    target["unexpected_contract_field"] = "must-fail"

    with pytest.raises(ValidationError, match="extra_forbidden"):
        RuntimeWriteOwnershipFixture.model_validate(payload)


def test_runtime_write_fixture_requires_unique_closed_migration_scenarios() -> None:
    missing = _fixture_payload()
    missing.pop("migration_scenarios")
    with pytest.raises(ValidationError, match="migration_scenarios"):
        RuntimeWriteOwnershipFixture.model_validate(missing)

    duplicate = _fixture_payload()
    duplicate["migration_scenarios"].append(duplicate["migration_scenarios"][0])
    with pytest.raises(ValidationError, match="migration scenario IDs must be unique"):
        RuntimeWriteOwnershipFixture.model_validate(duplicate)

    invalid_shape = _fixture_payload()
    invalid_shape["migration_scenarios"][0]["expected_effect"] = "full-rollback"
    with pytest.raises(ValidationError, match="valid migration scenario"):
        RuntimeWriteOwnershipFixture.model_validate(invalid_shape)


def test_runtime_write_inventories_match_independent_literal_fixture() -> None:
    fixture = _fixture()
    protected_operations = {(row.table, row.operation) for row in fixture.protected_operations}
    runtime_commands = {
        (row.command_id.value, row.issuer_id.value, row.database_role) for row in fixture.runtime_commands
    }
    operator_commands = {(row.command_id.value, row.database_role) for row in fixture.operator_commands}
    database_identities = {
        (row.database_role, row.role_name, row.forbidden_role, row.login) for row in fixture.database_identities
    }

    assert PROTECTED_TABLE_OPERATIONS == protected_operations
    assert set(CONTROL_TABLES) == set(fixture.control_tables)
    assert {
        (registration.command_id.value, registration.issuer_id.value, registration.database_role.value)
        for registration in RUNTIME_COMMAND_REGISTRATIONS
    } == runtime_commands
    assert {
        (registration.command_id.value, registration.database_role.value)
        for registration in OPERATOR_COMMAND_REGISTRATIONS
    } == operator_commands
    assert {
        (
            registration.database_role.value,
            registration.role_name,
            registration.forbidden_role.value,
            registration.login,
        )
        for registration in DATABASE_ROLE_IDENTITY_REGISTRATIONS
    } == database_identities
    assert {registration.command_id.value for registration in RUNTIME_COMMAND_REGISTRATIONS}.isdisjoint(
        registration.command_id.value for registration in OPERATOR_COMMAND_REGISTRATIONS
    )
    assert {
        (
            row.database_role,
            row.protected_dml,
            row.control_table_read,
            row.control_table_write,
            row.trigger_disable,
            row.replication,
            row.operator_bypass,
            row.positive_acceptance_owner,
        )
        for row in fixture.role_matrix
    } == {
        ("runtime", "epoch-only", False, False, False, False, False, "protected-db-epoch-runtime-write-ownership"),
        ("operator", "none", True, False, False, False, False, "operator-migration-entrypoint-security"),
    }


def test_generated_epoch_has_256_bits_and_serializes_without_raw_token() -> None:
    epoch = generate_runtime_write_epoch(release_identity="release-a", release_generation=1)
    raw_token = epoch.token.get_secret_value()
    serialized = epoch.model_dump_json()

    assert len(epoch.token_bytes) == 32
    assert len(epoch.token_digest) == 64
    assert raw_token not in serialized
    assert epoch.token_digest in serialized
    assert str(epoch.write_epoch_id) in serialized


@pytest.mark.parametrize(
    "raw_token",
    (
        "x" * 42,
        "x" * 42 + chr(0xE9),
    ),
)
def test_operator_epoch_token_uses_the_runtime_validation_contract(raw_token: str) -> None:
    with pytest.raises(ValidationError, match="token"):
        runtime_write_epoch_from_token(
            token=SecretStr(raw_token),
            release_identity="db-init",
            release_generation=1,
        )


def test_secret_contract_is_absent_from_public_and_runtime_surfaces() -> None:
    fixture = _fixture()
    surface_roots = {
        "artifact": (Path("frontend/src/types/api"),),
        "api": (Path("filomesa/presentation/api"),),
        "frontend": (Path("frontend/src"),),
        "runtime-cli": (Path("filomesa/presentation/cli"),),
    }
    forbidden_terms = (
        "app.runtime_write_epoch_token",
        "runtime_write_epoch_token",
        "runtime_write_token",
        "token_digest",
        "operator_bypass",
    )

    assert fixture.epoch_token.entropy_bytes == 32
    assert set(fixture.epoch_token.persisted_fields) == {"epoch_id", "token_digest"}
    assert set(fixture.epoch_token.forbidden_surfaces) == {
        "artifact",
        "log",
        "api",
        "frontend",
        "runtime-cli",
    }
    exempt_paths = set(fixture.epoch_token.cli_migration_entrypoint_exemption)
    for surface, roots in surface_roots.items():
        exposures: list[str] = []
        for root in roots:
            for path in root.rglob("*"):
                if path.is_file() and path.suffix in {".py", ".ts", ".tsx", ".json"}:
                    posix_path = path.as_posix()
                    content = path.read_text(encoding="utf-8")
                    terms = forbidden_terms
                    if surface == "runtime-cli" and posix_path in exempt_paths:
                        # Only the derived, non-secret `token_digest` identifier is exempt on
                        # this one file; the raw setting name / raw-token markers / bypass
                        # marker stay forbidden even here.
                        terms = tuple(term for term in forbidden_terms if term != "token_digest")
                    if any(term in content for term in terms):
                        exposures.append(posix_path)
        assert exposures == [], f"{surface} exposes runtime-write secret state: {exposures}"

    log_exposures: list[str] = []
    for path in Path("filomesa").rglob("*.py"):
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if any(marker in line for marker in ("logger.", "logging.")) and any(
                term in line for term in forbidden_terms
            ):
                log_exposures.append(f"{path.as_posix()}:{line_number}")
    assert log_exposures == []


def test_database_role_identity_rejects_missing_or_duplicate_registration(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.infrastructure.database.runtime_write_contract as contract

    monkeypatch.setattr(contract, "DATABASE_ROLE_IDENTITY_REGISTRATIONS", ())
    with pytest.raises(AppException, match="does not have exactly one identity"):
        database_role_identity(DatabaseRoleId.RUNTIME)

    duplicate = DatabaseRoleIdentityRegistration(
        database_role=DatabaseRoleId.RUNTIME,
        role_name="filomesa_runtime_copy",
        forbidden_role=DatabaseRoleId.OPERATOR,
    )
    monkeypatch.setattr(
        contract,
        "DATABASE_ROLE_IDENTITY_REGISTRATIONS",
        (*DATABASE_ROLE_IDENTITY_REGISTRATIONS, duplicate),
    )
    with pytest.raises(AppException, match="does not have exactly one identity"):
        database_role_identity(DatabaseRoleId.RUNTIME)


def test_runtime_command_registration_rejects_missing_or_duplicate_issuer(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.infrastructure.database.runtime_write_contract as contract

    monkeypatch.setattr(contract, "RUNTIME_COMMAND_REGISTRATIONS", ())
    with pytest.raises(AppException, match="does not have exactly one command"):
        runtime_command_registration(RuntimeWriteIssuerId.PUBLIC)

    duplicate = RuntimeCommandRegistration(
        command_id=RuntimeWriteCommandId.PUBLIC_PROTECTED_MUTATION,
        issuer_id=RuntimeWriteIssuerId.PUBLIC,
    )
    monkeypatch.setattr(contract, "RUNTIME_COMMAND_REGISTRATIONS", (*RUNTIME_COMMAND_REGISTRATIONS, duplicate))
    with pytest.raises(AppException, match="does not have exactly one command"):
        runtime_command_registration(RuntimeWriteIssuerId.PUBLIC)


def _unreachable_session_factory() -> AsyncSession:
    raise AssertionError("session_factory must not be called before the UnitOfWork is entered")


def test_runtime_write_unit_of_work_rejects_forged_grant_and_not_entered_binding() -> None:
    forged_grant = _RuntimeWriteGrant(
        token=SecretStr("secret"),
        registration=RUNTIME_COMMAND_REGISTRATIONS[0],
        owner_proof=RuntimeWriteOwnerProof(issuer_id=RuntimeWriteIssuerId.PUBLIC, identity="test"),
        seal=object(),
    )

    with pytest.raises(RuntimeError, match="canonical issuer grant"):
        RuntimeWriteUnitOfWork(_unreachable_session_factory, forged_grant)

    issuer = RuntimeWriteUnitOfWorkIssuer(
        _unreachable_session_factory,
        SecretStr("secret"),
        RuntimeWriteOwnerProof(issuer_id=RuntimeWriteIssuerId.PUBLIC, identity="test"),
    )
    uow = issuer.issue()

    assert issuer.owner_proof.identity == "test"
    with pytest.raises(RuntimeError, match="UnitOfWork not entered"):
        _ = uow.database_role_binding

    operator_uow = OperatorUnitOfWork(_unreachable_session_factory)
    with pytest.raises(RuntimeError, match="UnitOfWork not entered"):
        _ = operator_uow.database_role_binding


def test_operator_uow_is_absent_from_application_composition_roots() -> None:
    roots = (
        Path("filomesa/presentation/api"),
        Path("filomesa/presentation/dependencies"),
        Path("filomesa/infrastructure/server"),
    )
    exposures = [
        path.as_posix()
        for root in roots
        for path in root.rglob("*.py")
        if "OperatorUnitOfWork" in path.read_text(encoding="utf-8")
    ]

    assert exposures == []


def test_epoch_material_rejects_a_digest_not_owned_by_its_token() -> None:
    epoch = generate_runtime_write_epoch(release_identity="release-a", release_generation=1)

    with pytest.raises(AppException, match="token_digest does not match token"):
        RuntimeWriteEpochMaterial(
            write_epoch_id=epoch.write_epoch_id,
            token=SecretStr("different-runtime-write-token-000000000000000"),
            token_digest=epoch.token_digest,
            release_identity=epoch.release_identity,
            release_generation=epoch.release_generation,
        )
