"""Transactional operator workflows for the runtime cutover ledger."""

import uuid
from datetime import datetime
from typing import NoReturn

from pydantic import JsonValue

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.runtime_cutover_adapters import TrafficGatewayAdapterInterface
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.domain.value_objects.identifiers import CutoverId
from filomesa.domain.value_objects.runtime_cutover_state import RuntimeCutoverRecord
from filomesa.usecase.runtime_cutover import advance_cutover
from filomesa.usecase.runtime_cutover_contracts import (
    AdvanceRuntimeCutoverRequest,
    AdvanceRuntimeCutoverResponse,
    CreateRuntimeCutoverRequest,
    CreateRuntimeCutoverResponse,
    SuccessorCutoverSpec,
)
from filomesa.usecase.runtime_cutover_preflight_effects import PreflightGuardedEffects
from filomesa.usecase.runtime_cutover_traffic_effects import TrafficGuardedEffects, TrafficPostCommitEffect

__all__ = [
    "AdvanceRuntimeCutoverRequest",
    "AdvanceRuntimeCutoverResponse",
    "AdvanceRuntimeCutoverUseCase",
    "CreateRuntimeCutoverRequest",
    "CreateRuntimeCutoverResponse",
    "CreateRuntimeCutoverUseCase",
    "SuccessorCutoverSpec",
]

_PREFLIGHT_GUARDED_COMMANDS = frozenset(
    {
        CutoverCommand.RECORD_BACKUP,
        CutoverCommand.SEAL_PREFLIGHT,
        CutoverCommand.MIGRATE,
        CutoverCommand.EXPIRE_PREFLIGHT,
    }
)
_TRAFFIC_GUARDED_COMMANDS = frozenset(
    {
        CutoverCommand.BEGIN_OPEN_TRAFFIC,
        CutoverCommand.CONFIRM_TRAFFIC_OPEN,
        CutoverCommand.BEGIN_CLOSE_TRAFFIC,
        CutoverCommand.CONFIRM_TRAFFIC_CLOSED,
        CutoverCommand.RETRY_CLOSE_TRAFFIC,
        CutoverCommand.RECORD_TRAFFIC_CLOSE_FAILURE,
        CutoverCommand.RECORD_FORWARD_FIX,
    }
)


class CreateRuntimeCutoverUseCase:
    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: CreateRuntimeCutoverRequest) -> CreateRuntimeCutoverResponse:
        async with self._uow:
            db_now = await self._uow.runtime_cutover_creator.get_db_now()
            cutover = RuntimeCutoverRecord(
                cutover_id=uuid.uuid4(),
                state=CutoverState.PLANNED,
                environment_identity=request.environment_identity,
                deployment_identity=request.deployment_identity,
                migration_identity=request.migration_identity,
                schema_identity=request.schema_identity,
                release_identity=request.release_identity,
                release_generation=1,
                transition_generation=1,
                proof=request.proof,
                created_at=db_now,
                updated_at=db_now,
            )
            if not await self._uow.runtime_cutover_creator.create_cutover(cutover):
                _reject("A cutover already owns this environment and migration identity")
            await self._uow.commit()
        return CreateRuntimeCutoverResponse(cutover=cutover)


class AdvanceRuntimeCutoverUseCase:
    def __init__(self, uow: UnitOfWorkInterface, traffic_gateway: TrafficGatewayAdapterInterface) -> None:
        self._uow = uow
        self._traffic_gateway = traffic_gateway
        self._preflight_effects = PreflightGuardedEffects(uow)
        self._traffic_effects = TrafficGuardedEffects(traffic_gateway)

    async def execute(self, request: AdvanceRuntimeCutoverRequest) -> AdvanceRuntimeCutoverResponse:
        post_commit_effect: TrafficPostCommitEffect | None = None
        async with self._uow:
            current = await self._uow.runtime_cutover.get_cutover(request.cutover_id)
            if current is None:
                _reject("Runtime cutover does not exist")
            transition = advance_cutover(
                state=current.state,
                command=request.command,
                transition_generation=current.transition_generation,
                release_generation=current.release_generation,
            )
            db_now = await self._uow.runtime_cutover.get_db_now()
            proof = await self._prepare_guarded_effect(request, current, db_now)
            if request.command in _TRAFFIC_GUARDED_COMMANDS:
                prepared = await self._traffic_effects.apply(request, current)
                proof = prepared.proof
                post_commit_effect = prepared.post_commit_effect
            successor_cutover_id = await self._prepare_successor(request, current, db_now)
            next_release_identity = (
                request.forward_fix_release_identity if request.command == CutoverCommand.RECORD_FORWARD_FIX else None
            )
            updated = await self._uow.runtime_cutover.advance(
                cutover_id=current.cutover_id,
                expected_state=current.state,
                expected_transition_generation=current.transition_generation,
                next_state=transition.next_state,
                next_release_generation=transition.next_release_generation,
                proof=proof,
                superseded_by=successor_cutover_id,
                next_release_identity=next_release_identity,
            )
            if updated is None:
                _reject("Runtime cutover generation changed concurrently")
            await self._uow.commit()
        if post_commit_effect is not None:
            await post_commit_effect.apply(self._traffic_gateway)
        return AdvanceRuntimeCutoverResponse(cutover=updated)

    async def _prepare_guarded_effect(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
        db_now: datetime,
    ) -> dict[str, JsonValue]:
        """Validate and perform the external/guarded effect for one command.

        Returns the proof dict to persist for this transition. For most commands
        this is `request.proof` unchanged. Two-phase traffic commands are handled
        in `execute()` because BEGIN traffic needs a post-commit external effect.
        """
        if request.command in _PREFLIGHT_GUARDED_COMMANDS:
            prepared_proof = await self._preflight_effects.apply(request, current, db_now)
            if prepared_proof is not None:
                return prepared_proof
        # CONFIRM_QUIESCENCE, CONFIRM_DRAIN, CONFIRM_WRITERS_STOPPED, CONFIRM_RECOVERY,
        # CONFIRM_CONSUMERS, CONFIRM_READINESS, and RECORD_POST_MIGRATION_FAILURE carry
        # no external effect and no proof-content contract beyond `advance_cutover`'s
        # state-legality check: the caller's proof is simply recorded as-is. RECORD_BACKUP
        # is preflight-guarded above and returns its own augmented proof instead of
        # falling through to here.
        return request.proof

    async def _prepare_successor(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
        db_now: datetime,
    ) -> CutoverId | None:
        if request.command != CutoverCommand.CREATE_SUCCESSOR_CUTOVER:
            if request.successor is not None:
                _reject("A successor is only valid for the successor command")
            return None
        successor_spec = request.successor
        if successor_spec is None:
            _reject("The successor command requires one planned successor")
        if (
            successor_spec.migration_identity == current.migration_identity
            and successor_spec.schema_identity == current.schema_identity
        ):
            _reject("An application-only fix must use the forward-fix command")
        # Idempotent retry: a prior attempt may have created the successor row
        # but crashed before this cutover's own CAS advance() committed, so a
        # retry of CREATE_SUCCESSOR_CUTOVER must resume rather than fail. The
        # retry is only valid when it resubmits the exact same successor spec;
        # a retry with a different spec against an already-created successor
        # is rejected.
        existing = await self._uow.runtime_cutover.get_cutover_by_environment_and_migration(
            environment_identity=current.environment_identity,
            migration_identity=successor_spec.migration_identity,
        )
        if existing is not None:
            if (
                existing.deployment_identity != successor_spec.deployment_identity
                or existing.schema_identity != successor_spec.schema_identity
                or existing.release_identity != successor_spec.release_identity
            ):
                _reject("A different successor cutover already exists for this migration identity")
            return existing.cutover_id
        successor = RuntimeCutoverRecord(
            cutover_id=uuid.uuid4(),
            state=CutoverState.PLANNED,
            environment_identity=current.environment_identity,
            deployment_identity=successor_spec.deployment_identity,
            migration_identity=successor_spec.migration_identity,
            schema_identity=successor_spec.schema_identity,
            release_identity=successor_spec.release_identity,
            release_generation=1,
            transition_generation=1,
            proof=successor_spec.proof,
            created_at=db_now,
            updated_at=db_now,
        )
        if not await self._uow.runtime_cutover.create_cutover(successor):
            _reject("The successor cutover already exists")
        return successor.cutover_id


def _reject(message: str) -> NoReturn:
    raise AppException(ValidationErrorCode.FIELD_INVALID, message)
