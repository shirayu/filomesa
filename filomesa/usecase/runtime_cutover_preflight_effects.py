"""Preflight-sealing guarded effects for the runtime cutover ledger.

RECORD_BACKUP, SEAL_PREFLIGHT, and EXPIRE_PREFLIGHT are owned by this task
(`cutover.preflight`, preflight-fail-closed-real-db-acceptance). MIGRATE (`cutover.migration-atomic`,
operator-migration-entrypoint-security) delegates to the current `cutover_migrate_entrypoint` SECURITY DEFINER
function instead of a plain UPDATE, so nonce consume, legacy backfill,
trigger install, and epoch activation happen atomically behind one
EXECUTE-only operator surface; this module still owns validating the
freshness/identity/tamper preconditions MIGRATE requires before it may call
that entrypoint.

Fail-closed invariants enforced here, per the runtime cutover contract's
"Preflight freshness and replay" section:

- Exact 900-second artifact lifetime, decided by the DB clock: `issued_at <=
  db_now < expires_at` is valid, `db_now == expires_at` is stale (the `>`
  comparison at MIGRATE/consume time and `<=` at EXPIRE_PREFLIGHT time make
  the boundary itself, not just the CHECK constraint on the stored row,
  reject equality).
- One-shot nonce: a nonce can only ever be consumed once; a second MIGRATE
  attempt with the same nonce is a no-op rejection, never a silent replay.
- Identity match: the artifact's environment/deployment/migration/schema
  identity must equal the current cutover row's; a wrong-identity artifact
  has zero migration effect.
- Tamper: the artifact digest supplied at MIGRATE must equal the digest
  recorded at SEAL_PREFLIGHT time; mutating the digest (or any input that
  changes it, since callers are expected to hash the full artifact) makes
  MIGRATE reject.
- Backup-gated seal: SEAL_PREFLIGHT only succeeds when the `backup_identity`
  it is sealing was actually recorded by a prior RECORD_BACKUP on this exact
  cutover -- the two are cross-checked through `current.proof`, not merely
  two independently-supplied strings that happen to share a value.
- Expiry requires a new backup: EXPIRE_PREFLIGHT returns the cutover to
  WRITERS_STOPPED (not back to PREFLIGHT_SEALED or BACKED_UP), so the state
  machine itself forces a fresh RECORD_BACKUP -> SEAL_PREFLIGHT pair before
  any new preflight artifact can be sealed; an expired artifact can never be
  revived.
"""

from datetime import datetime, timedelta
from typing import NoReturn

from pydantic import JsonValue

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand
from filomesa.domain.value_objects.runtime_cutover_state import (
    RuntimeCutoverRecord,
    RuntimePreflightArtifact,
)
from filomesa.usecase.runtime_cutover_contracts import AdvanceRuntimeCutoverRequest

_PREFLIGHT_LIFETIME = timedelta(seconds=900)

# Proof key RECORD_BACKUP commits its verified backup identity under, so a
# later SEAL_PREFLIGHT can cross-check the caller-supplied `backup_identity`
# against the backup this exact cutover actually recorded, instead of
# trusting an independently-supplied string with no link to RECORD_BACKUP.
BACKUP_IDENTITY_PROOF_KEY = "backup_identity"


class PreflightGuardedEffects:
    """Validate and perform the RECORD_BACKUP/SEAL_PREFLIGHT/MIGRATE/EXPIRE_PREFLIGHT guarded effects."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def apply(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
        db_now: datetime,
    ) -> dict[str, JsonValue] | None:
        if request.command == CutoverCommand.RECORD_BACKUP:
            return self._record_backup(request)
        if request.command == CutoverCommand.SEAL_PREFLIGHT:
            await self._seal_preflight(request, current, db_now)
        elif request.command == CutoverCommand.MIGRATE:
            await self._migrate(request, current, db_now)
        elif request.command == CutoverCommand.EXPIRE_PREFLIGHT:
            await self._expire_preflight(current, db_now)
        return None

    def _record_backup(self, request: AdvanceRuntimeCutoverRequest) -> dict[str, JsonValue]:
        if request.backup_identity is None:
            _reject("Recording a backup requires a backup identity")
        return {**request.proof, BACKUP_IDENTITY_PROOF_KEY: request.backup_identity}

    async def _seal_preflight(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
        db_now: datetime,
    ) -> None:
        if request.preflight_nonce is None or request.artifact_digest is None or request.backup_identity is None:
            _reject("Sealing preflight requires nonce, artifact digest, and backup identity")
        recorded_backup_identity = current.proof.get(BACKUP_IDENTITY_PROOF_KEY)
        if recorded_backup_identity is None or recorded_backup_identity != request.backup_identity:
            _reject("Sealing preflight requires the backup identity recorded by this cutover's own RECORD_BACKUP")
        artifact = RuntimePreflightArtifact(
            nonce=request.preflight_nonce,
            cutover_id=current.cutover_id,
            artifact_digest=request.artifact_digest,
            backup_identity=request.backup_identity,
            environment_identity=current.environment_identity,
            deployment_identity=current.deployment_identity,
            migration_identity=current.migration_identity,
            schema_identity=current.schema_identity,
            issued_at=db_now,
            expires_at=db_now + _PREFLIGHT_LIFETIME,
        )
        if not await self._uow.runtime_cutover.seal_preflight(artifact):
            _reject("Preflight nonce has already been sealed")

    async def _migrate(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
        db_now: datetime,
    ) -> None:
        if request.preflight_nonce is None or request.artifact_digest is None:
            _reject("Migration requires a sealed preflight nonce and its artifact digest")
        if (
            request.write_epoch_id is None
            or request.epoch_token_digest is None
            or request.epoch_release_identity is None
            or request.epoch_release_generation is None
        ):
            _reject("Migration requires epoch id, token digest, release identity, and release generation")
        if not await self._uow.runtime_cutover.migrate_durable_runtime_state(
            nonce=request.preflight_nonce,
            cutover=current,
            artifact_digest=request.artifact_digest,
            db_now=db_now,
            write_epoch_id=request.write_epoch_id,
            token_digest=request.epoch_token_digest,
            release_identity=request.epoch_release_identity,
            release_generation=request.epoch_release_generation,
        ):
            _reject("Preflight proof is absent, expired, consumed, tampered, or belongs to another deployment identity")

    async def _expire_preflight(self, current: RuntimeCutoverRecord, db_now: datetime) -> None:
        if not await self._uow.runtime_cutover.expire_preflight(
            cutover_id=current.cutover_id,
            db_now=db_now,
        ):
            _reject("No expired preflight proof belongs to this cutover")


def _reject(message: str) -> NoReturn:
    raise AppException(ValidationErrorCode.FIELD_INVALID, message)
