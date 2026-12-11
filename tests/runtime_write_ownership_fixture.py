"""Closed parser for the independent runtime-write ownership fixture."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from filomesa.infrastructure.database.runtime_write_contract import (
    OperatorDatabaseCommandId,
    RuntimeWriteCommandId,
    RuntimeWriteIssuerId,
)

RUNTIME_WRITE_OWNERSHIP_FIXTURE_PATH = Path("tests/fixtures/runtime-write-ownership.json")


class ClosedExpectation(BaseModel):
    """Reject fixture drift instead of silently discarding contract fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class ProtectedOperationExpectation(ClosedExpectation):
    table: str
    operation: str


class RuntimeCommandExpectation(ClosedExpectation):
    command_id: RuntimeWriteCommandId
    issuer_id: RuntimeWriteIssuerId
    database_role: str


class OperatorCommandExpectation(ClosedExpectation):
    command_id: OperatorDatabaseCommandId
    database_role: str


class DatabaseIdentityExpectation(ClosedExpectation):
    database_role: str
    role_name: str
    forbidden_role: str
    login: bool


class RoleMatrixExpectation(ClosedExpectation):
    database_role: str
    protected_dml: str
    control_table_read: bool
    control_table_write: bool
    trigger_disable: bool
    replication: bool
    operator_bypass: bool
    positive_acceptance_owner: str


class EpochTokenExpectation(ClosedExpectation):
    entropy_bytes: int
    persisted_fields: tuple[str, ...]
    forbidden_surfaces: tuple[str, ...]
    # The only production file allowed to reference the non-secret `token_digest`
    # field name on the `runtime-cli` surface: the cutover MIGRATE entrypoint caller,
    # which must derive `RuntimeWriteEpochMaterial` (never the raw token) to invoke the
    # SECURITY DEFINER `cutover_migrate_entrypoint` function (operator-migration-entrypoint-security). Every other
    # forbidden term (the raw setting name, `runtime_write_token`, `operator_bypass`)
    # stays fully forbidden even in this one file; only the `token_digest` identifier
    # is exempted here, and only for this one path.
    cli_migration_entrypoint_exemption: tuple[str, ...] = Field(default_factory=tuple)


class MigrationScenarioExpectation(ClosedExpectation):
    # lint: primitive-type-exempt - independent fixture scenario identity, not a production identifier
    scenario_id: str = Field(min_length=1)
    valid: bool
    expected_selection: str | None = Field(default=None, min_length=1)
    expected_revision_delta: int | None = None
    expected_settlement_generation: int | None = Field(default=None, ge=1)
    expected_effect: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def require_exact_result_shape(self) -> MigrationScenarioExpectation:
        if self.valid:
            if (
                self.expected_selection is None
                or self.expected_revision_delta is None
                or self.expected_settlement_generation is None
                or self.expected_effect is not None
            ):
                raise ValueError("valid migration scenario requires only selection, revision, and generation")
        elif (
            self.expected_effect is None
            or self.expected_selection is not None
            or self.expected_revision_delta is not None
            or self.expected_settlement_generation is not None
        ):
            raise ValueError("invalid migration scenario requires only an expected effect")
        return self


class RuntimeWriteOwnershipFixture(ClosedExpectation):
    protected_operations: tuple[ProtectedOperationExpectation, ...]
    control_tables: tuple[str, ...]
    runtime_commands: tuple[RuntimeCommandExpectation, ...]
    operator_commands: tuple[OperatorCommandExpectation, ...]
    database_identities: tuple[DatabaseIdentityExpectation, ...]
    role_matrix: tuple[RoleMatrixExpectation, ...]
    epoch_token: EpochTokenExpectation
    migration_scenarios: tuple[MigrationScenarioExpectation, ...]

    @model_validator(mode="after")
    def require_unique_migration_scenario_ids(self) -> RuntimeWriteOwnershipFixture:
        scenario_keys = tuple(scenario.scenario_id for scenario in self.migration_scenarios)
        if len(scenario_keys) != len(set(scenario_keys)):
            raise ValueError("migration scenario IDs must be unique")
        return self


def load_runtime_write_ownership_fixture() -> RuntimeWriteOwnershipFixture:
    """Load the checked-in fixture through its closed schema."""
    return RuntimeWriteOwnershipFixture.model_validate_json(
        RUNTIME_WRITE_OWNERSHIP_FIXTURE_PATH.read_text(encoding="utf-8")
    )
