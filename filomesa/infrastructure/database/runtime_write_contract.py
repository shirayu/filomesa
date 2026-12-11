"""Closed runtime-write database ownership contract."""

from __future__ import annotations

import base64
import hashlib
import secrets
import uuid
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import EpochTokenDigest, WriteEpochId
from filomesa.domain.value_objects.runtime_cutover_identifiers import ReleaseGeneration
from filomesa.infrastructure.config.runtime_write import (
    RuntimeWriteEpochToken,
    validate_runtime_write_epoch_token,
)

PROTECTED_TABLES = (
    "chat_sessions",
    "chat_messages",
    "workflow_executions",
    "workflow_execution_steps",
    "chat_session_settlements",
    "durable_chat_actions",
)
PROTECTED_OPERATIONS = ("INSERT", "UPDATE", "DELETE")
PROTECTED_TABLE_OPERATIONS = frozenset(
    (table, operation) for table in PROTECTED_TABLES for operation in PROTECTED_OPERATIONS
)
CONTROL_TABLES = (
    "installation_state",
    "runtime_write_epochs",
    "runtime_cutovers",
    "runtime_preflight_artifacts",
    "setup_claims",
)

RUNTIME_DATABASE_ROLE = "filomesa_runtime"
OPERATOR_DATABASE_ROLE = "filomesa_operator"
RUNTIME_EPOCH_SETTING = "app.runtime_write_epoch_token"
EPOCH_TOKEN_ENTROPY_BYTES = 32


class DatabaseRoleId(StrEnum):
    """Database role category used by checked-in command registration."""

    RUNTIME = "runtime"
    OPERATOR = "operator"


class DatabaseRoleIdentityRegistration(BaseModel):
    """One credential-free database capability role and its opposite role."""

    model_config = ConfigDict(frozen=True)

    database_role: DatabaseRoleId
    role_name: str = Field(min_length=1)
    forbidden_role: DatabaseRoleId
    login: bool = False


DATABASE_ROLE_IDENTITY_REGISTRATIONS = (
    DatabaseRoleIdentityRegistration(
        database_role=DatabaseRoleId.RUNTIME,
        role_name=RUNTIME_DATABASE_ROLE,
        forbidden_role=DatabaseRoleId.OPERATOR,
    ),
    DatabaseRoleIdentityRegistration(
        database_role=DatabaseRoleId.OPERATOR,
        role_name=OPERATOR_DATABASE_ROLE,
        forbidden_role=DatabaseRoleId.RUNTIME,
    ),
)


def database_role_identity(database_role: DatabaseRoleId) -> DatabaseRoleIdentityRegistration:
    """Return the sole checked-in identity registration for a database role."""
    matches = tuple(
        registration
        for registration in DATABASE_ROLE_IDENTITY_REGISTRATIONS
        if registration.database_role is database_role
    )
    if len(matches) != 1:
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            f"Database role {database_role.value} does not have exactly one identity registration",
        )
    return matches[0]


class RuntimeWriteIssuerId(StrEnum):
    """Only application owners allowed to issue runtime-write capabilities."""

    PUBLIC = "public"
    BACKGROUND = "background"
    RECOVERY = "recovery"
    MAINTENANCE = "maintenance"
    MANUAL_UI_CHECK_CLI = "manual-ui-check-cli"
    BROWSER_CHECK_CLEANUP = "browser-check-cleanup"


class RuntimeWriteCommandId(StrEnum):
    """Runtime commands that may receive an epoch-bound transaction."""

    PUBLIC_PROTECTED_MUTATION = "public-protected-mutation"
    STREAM_BACKGROUND_WRITE = "stream-background-write"
    MANDATORY_RECOVERY_WRITE = "mandatory-recovery-write"
    MAINTENANCE_CLEANUP_OLD_SESSIONS = "maintenance-cleanup-old-sessions"
    MANUAL_UI_CHECK_USER_DELETE = "manual-ui-check-user-delete"
    BROWSER_CHECK_USER_CLEANUP = "browser-check-user-cleanup"


class OperatorDatabaseCommandId(StrEnum):
    """Operator-only database commands."""

    MIGRATE_DURABLE_RUNTIME_STATE = "migrate-durable-runtime-state"
    RESET_USER_PASSWORD = "reset-user-password"


class RuntimeCommandRegistration(BaseModel):
    """One runtime command and its sole capability issuer."""

    model_config = ConfigDict(frozen=True)

    command_id: RuntimeWriteCommandId
    issuer_id: RuntimeWriteIssuerId
    database_role: DatabaseRoleId = DatabaseRoleId.RUNTIME


class OperatorCommandRegistration(BaseModel):
    """One operator command that cannot be registered in application DI."""

    model_config = ConfigDict(frozen=True)

    command_id: OperatorDatabaseCommandId
    database_role: DatabaseRoleId = DatabaseRoleId.OPERATOR


RUNTIME_COMMAND_REGISTRATIONS = (
    RuntimeCommandRegistration(
        command_id=RuntimeWriteCommandId.PUBLIC_PROTECTED_MUTATION,
        issuer_id=RuntimeWriteIssuerId.PUBLIC,
    ),
    RuntimeCommandRegistration(
        command_id=RuntimeWriteCommandId.STREAM_BACKGROUND_WRITE,
        issuer_id=RuntimeWriteIssuerId.BACKGROUND,
    ),
    RuntimeCommandRegistration(
        command_id=RuntimeWriteCommandId.MANDATORY_RECOVERY_WRITE,
        issuer_id=RuntimeWriteIssuerId.RECOVERY,
    ),
    RuntimeCommandRegistration(
        command_id=RuntimeWriteCommandId.MAINTENANCE_CLEANUP_OLD_SESSIONS,
        issuer_id=RuntimeWriteIssuerId.MAINTENANCE,
    ),
    RuntimeCommandRegistration(
        command_id=RuntimeWriteCommandId.MANUAL_UI_CHECK_USER_DELETE,
        issuer_id=RuntimeWriteIssuerId.MANUAL_UI_CHECK_CLI,
    ),
    RuntimeCommandRegistration(
        command_id=RuntimeWriteCommandId.BROWSER_CHECK_USER_CLEANUP,
        issuer_id=RuntimeWriteIssuerId.BROWSER_CHECK_CLEANUP,
    ),
)
OPERATOR_COMMAND_REGISTRATIONS = (
    OperatorCommandRegistration(command_id=OperatorDatabaseCommandId.MIGRATE_DURABLE_RUNTIME_STATE),
    OperatorCommandRegistration(command_id=OperatorDatabaseCommandId.RESET_USER_PASSWORD),
)


class RuntimeWriteOwnerProof(BaseModel):
    """Non-secret identity proving which composition owner issued a capability."""

    model_config = ConfigDict(frozen=True)

    issuer_id: RuntimeWriteIssuerId
    identity: str = Field(min_length=1)


def runtime_command_registration(issuer_id: RuntimeWriteIssuerId) -> RuntimeCommandRegistration:
    """Return the sole checked-in registration for one issuer."""
    matches = tuple(
        registration for registration in RUNTIME_COMMAND_REGISTRATIONS if registration.issuer_id == issuer_id
    )
    if len(matches) != 1:
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            f"Runtime-write issuer {issuer_id.value} does not have exactly one command registration",
        )
    return matches[0]


class RuntimeWriteEpochMaterial(BaseModel):
    """Generated epoch material; serialization masks the runtime secret."""

    model_config = ConfigDict(frozen=True)

    write_epoch_id: WriteEpochId
    token: RuntimeWriteEpochToken
    token_digest: EpochTokenDigest
    release_identity: str = Field(min_length=1, max_length=160)
    release_generation: ReleaseGeneration

    @model_validator(mode="after")
    def validate_token_digest(self) -> RuntimeWriteEpochMaterial:
        """Reject material whose persistable digest does not bind its token."""
        token = self.token.get_secret_value()
        expected_digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        if not secrets.compare_digest(self.token_digest, expected_digest):
            raise AppException(DatabaseErrorCode.QUERY_ERROR, "token_digest does not match token")
        return self

    @property
    def token_bytes(self) -> bytes:
        """Decode the URL-safe token without exposing it through serialization."""
        token = self.token.get_secret_value()
        padding = "=" * (-len(token) % 4)
        return base64.urlsafe_b64decode(token + padding)


def generate_runtime_write_epoch(
    *,
    release_identity: str,
    release_generation: ReleaseGeneration,
) -> RuntimeWriteEpochMaterial:
    """Generate a 256-bit epoch token and its persistable digest."""
    token_bytes = secrets.token_bytes(EPOCH_TOKEN_ENTROPY_BYTES)
    token = base64.urlsafe_b64encode(token_bytes).rstrip(b"=").decode("ascii")
    return runtime_write_epoch_from_token(
        token=SecretStr(token),
        release_identity=release_identity,
        release_generation=release_generation,
    )


def runtime_write_epoch_from_token(
    *,
    token: SecretStr,
    release_identity: str,
    release_generation: ReleaseGeneration,
) -> RuntimeWriteEpochMaterial:
    """Build validated epoch material from operator-supplied secret input."""
    validated_token = validate_runtime_write_epoch_token(token)
    raw_token = validated_token.get_secret_value()
    return RuntimeWriteEpochMaterial(
        write_epoch_id=uuid.uuid4(),
        token=validated_token,
        token_digest=hashlib.sha256(raw_token.encode("ascii")).hexdigest(),
        release_identity=release_identity,
        release_generation=release_generation,
    )
