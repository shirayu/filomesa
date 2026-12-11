"""Operator commands for the ordered runtime cutover ledger."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
from typing import Any

from pydantic import SecretStr, TypeAdapter, ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand
from filomesa.domain.value_objects.identifiers import WriteEpochId
from filomesa.domain.value_objects.runtime_cutover_identifiers import ReleaseGeneration
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand, BaseCommandGroup
from filomesa.presentation.cli.common import print_cli_error
from filomesa.presentation.constants import EnvVar


def _create_uow(db_manager: Any) -> Any:
    from sqlalchemy.ext.asyncio import AsyncSession

    from filomesa.infrastructure.database.unit_of_work import OperatorUnitOfWork

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    return OperatorUnitOfWork(session_factory)


_PROOF_ADAPTER: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])


def _proof(raw: str) -> dict[str, Any]:
    value: Any = json.loads(raw)
    if not isinstance(value, dict):
        raise AppException(ValidationErrorCode.FIELD_INVALID, "proof must be a JSON object")
    return _PROOF_ADAPTER.validate_python(value)


def _reject_secret_bearing_proof(proof: dict[str, Any], forbidden_values: tuple[str, ...]) -> None:
    """Reject free-form proof artifacts before they can become ledger/output surfaces."""
    serialized = json.dumps(proof, sort_keys=True, separators=(",", ":"))
    if any(value and value in serialized for value in forbidden_values):
        raise AppException(ValidationErrorCode.FIELD_INVALID, "proof must not contain operator secrets")


def _print_error(error: AppException | ValidationError | ValueError, *, title: str) -> None:
    if isinstance(error, AppException):
        print_cli_error(error, title=title)
    else:
        rich_console.print_error(str(error), title=title)


async def _create(database_url: str, request: Any):
    from filomesa.infrastructure.database.connection import DatabaseManager
    from filomesa.usecase.operate_runtime_cutover import CreateRuntimeCutoverUseCase

    db_manager = DatabaseManager(database_url)
    try:
        return (await CreateRuntimeCutoverUseCase(_create_uow(db_manager)).execute(request)).cutover
    finally:
        await db_manager.close()


async def _advance(database_url: str, request: Any):
    from filomesa.infrastructure.database.connection import DatabaseManager
    from filomesa.infrastructure.runtime_cutover.traffic_gateway import TrafficGatewayAdapter
    from filomesa.usecase.operate_runtime_cutover import AdvanceRuntimeCutoverUseCase

    db_manager = DatabaseManager(database_url)
    try:
        use_case = AdvanceRuntimeCutoverUseCase(_create_uow(db_manager), TrafficGatewayAdapter())
        return (await use_case.execute(request)).cutover
    finally:
        await db_manager.close()


class CreateCutoverCommand(BaseCommand):
    name = "create"
    help = "Create one planned runtime cutover"
    requires_database = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--environment", required=True)
        parser.add_argument("--deployment", required=True)
        parser.add_argument("--migration", required=True)
        parser.add_argument("--schema", required=True)
        parser.add_argument("--release", required=True)
        parser.add_argument("--proof-json", required=True)

    def handle(self, args: argparse.Namespace) -> bool:
        from filomesa.usecase.operate_runtime_cutover import CreateRuntimeCutoverRequest

        try:
            request = CreateRuntimeCutoverRequest(
                environment_identity=args.environment,
                deployment_identity=args.deployment,
                migration_identity=args.migration,
                schema_identity=args.schema,
                release_identity=args.release,
                proof=_proof(args.proof_json),
            )
            cutover = asyncio.run(_create(args.database_url, request))
        except (AppException, ValidationError, ValueError) as error:
            _print_error(error, title="Runtime Cutover Create Failed")
            return False
        rich_console.print_plain(cutover.model_dump_json())
        return True


class AdvanceCutoverCommand(BaseCommand):
    name = "advance"
    help = "Advance one runtime cutover through its next fenced transition"
    requires_database = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("cutover_id")
        parser.add_argument("transition", choices=tuple(command.value for command in CutoverCommand))
        parser.add_argument("--proof-json", required=True)
        parser.add_argument("--preflight-nonce")
        parser.add_argument("--artifact-digest")
        parser.add_argument("--backup-identity")
        parser.add_argument("--successor-deployment")
        parser.add_argument("--successor-migration")
        parser.add_argument("--successor-schema")
        parser.add_argument("--successor-release")
        parser.add_argument("--gateway-generation", help="New gateway generation for begin-open-traffic")
        parser.add_argument(
            "--close-intent-id",
            help="Close intent identity for begin-close-traffic and retry-close-traffic",
        )
        parser.add_argument(
            "--readback-proof",
            help="Authoritative read-back proof for confirm-traffic-open and confirm-traffic-closed",
        )
        parser.add_argument(
            "--forward-fix-release",
            help="New application-only release identity for record-forward-fix",
        )
        parser.add_argument(
            "--epoch-release",
            help="New runtime-write release identity to activate for migrate",
        )
        parser.add_argument(
            "--epoch-generation",
            type=int,
            help="New runtime-write release generation to activate for migrate",
        )

    def handle(self, args: argparse.Namespace) -> bool:
        from filomesa.usecase.operate_runtime_cutover import AdvanceRuntimeCutoverRequest

        try:
            command = CutoverCommand(args.transition)
            write_epoch_id, epoch_token_digest, epoch_forbidden_values = self._epoch_material_for_cli(args)
            epoch_release_generation: ReleaseGeneration | None = args.epoch_generation
            proof = _proof(args.proof_json)
            if command == CutoverCommand.MIGRATE:
                _reject_secret_bearing_proof(
                    proof,
                    epoch_forbidden_values + _database_url_secrets(args.database_url),
                )
            request = AdvanceRuntimeCutoverRequest(
                cutover_id=args.cutover_id,
                command=command,
                proof=proof,
                preflight_nonce=args.preflight_nonce,
                artifact_digest=args.artifact_digest,
                backup_identity=args.backup_identity,
                successor=self._successor(args),
                gateway_generation=args.gateway_generation,
                close_intent_id=args.close_intent_id,
                readback_proof=args.readback_proof,
                forward_fix_release_identity=args.forward_fix_release,
                write_epoch_id=write_epoch_id,
                epoch_token_digest=epoch_token_digest,
                epoch_release_identity=args.epoch_release,
                epoch_release_generation=epoch_release_generation,
            )
            cutover = asyncio.run(_advance(args.database_url, request))
        except (AppException, ValidationError, ValueError) as error:
            _print_error(error, title="Runtime Cutover Advance Failed")
            return False
        rich_console.print_plain(cutover.model_dump_json())
        return True

    def _epoch_material(self, args: argparse.Namespace) -> tuple[WriteEpochId, str] | tuple[None, None]:
        write_epoch_id, epoch_token_digest, _ = self._epoch_material_for_cli(args)
        if write_epoch_id is None or epoch_token_digest is None:
            return None, None
        return write_epoch_id, epoch_token_digest

    def _epoch_material_for_cli(
        self, args: argparse.Namespace
    ) -> tuple[WriteEpochId | None, str | None, tuple[str, ...]]:
        """Derive non-secret epoch material for migrate without ever logging the raw token.

        The raw token is only ever accepted via `FILOMESA_CUTOVER_EPOCH_TOKEN` or an
        interactive `getpass` prompt -- never a `--flag=value` CLI argument, which would
        otherwise be visible in `ps`, shell history, and process-launch audit logs. Only
        the derived `write_epoch_id`/`token_digest` (never the raw token) cross into the
        use case request, and neither is echoed by this command.
        """
        if args.transition != CutoverCommand.MIGRATE.value:
            return None, None, ()
        raw_token = os.environ.get(EnvVar.CUTOVER_EPOCH_TOKEN.value)
        if raw_token is None:
            raw_token = getpass.getpass("Runtime write epoch token: ")
        if not raw_token:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "migrate requires a non-empty epoch token")
        if args.epoch_release is None or args.epoch_generation is None:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "migrate requires --epoch-release and --epoch-generation",
            )

        from filomesa.infrastructure.database.runtime_write_contract import runtime_write_epoch_from_token

        epoch_generation: ReleaseGeneration = args.epoch_generation
        material = runtime_write_epoch_from_token(
            token=SecretStr(raw_token),
            release_identity=args.epoch_release,
            release_generation=epoch_generation,
        )
        write_epoch_id: WriteEpochId = material.write_epoch_id
        return write_epoch_id, material.token_digest, (raw_token,)

    def _successor(self, args: argparse.Namespace) -> Any | None:
        from filomesa.usecase.operate_runtime_cutover import SuccessorCutoverSpec

        values = (
            args.successor_deployment,
            args.successor_migration,
            args.successor_schema,
            args.successor_release,
        )
        if all(value is None for value in values):
            return None
        if any(value is None for value in values):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "all successor identity options are required together",
            )
        return SuccessorCutoverSpec(
            deployment_identity=args.successor_deployment,
            migration_identity=args.successor_migration,
            schema_identity=args.successor_schema,
            release_identity=args.successor_release,
            proof=_proof(args.proof_json),
        )


def _database_url_secrets(database_url: str) -> tuple[str, ...]:
    password_separator = "://"
    if password_separator not in database_url:
        return ()
    authority = database_url.split(password_separator, 1)[1].split("/", 1)[0]
    if "@" not in authority:
        return ()
    credential = authority.rsplit("@", 1)[0]
    if ":" not in credential:
        return (credential,)
    username, password = credential.split(":", 1)
    return tuple(value for value in (username, password) if value)


class RuntimeCutoverCommands(BaseCommandGroup):
    name = "cutover"
    help = "Operate the ordered runtime cutover ledger"
    commands = {
        "create": CreateCutoverCommand,
        "advance": AdvanceCutoverCommand,
    }
