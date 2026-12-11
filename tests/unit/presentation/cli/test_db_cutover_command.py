"""Runtime cutover CLI command execution and lifecycle checks."""

import argparse
import importlib
import uuid

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand
from filomesa.presentation.cli.db.cutover import (
    AdvanceCutoverCommand,
    CreateCutoverCommand,
    _proof,
    _reject_secret_bearing_proof,
)
from filomesa.presentation.constants import EnvVar
from filomesa.usecase.operate_runtime_cutover import AdvanceRuntimeCutoverRequest, CreateRuntimeCutoverRequest


def test_create_cutover_command_handles_success_and_closes_db_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.presentation.cli.db.cutover as cutover_cli

    class CutoverJson:
        def model_dump_json(self) -> str:
            return '{"cutover_id":"cutover-1"}'

    async def fake_create(database_url: str, request: CreateRuntimeCutoverRequest) -> CutoverJson:
        assert database_url == "postgresql+asyncpg://operator:password@db/filomesa"
        assert request.proof == {"ticket": "change-1"}
        return CutoverJson()

    printed: list[str] = []
    monkeypatch.setattr(cutover_cli, "_create", fake_create)
    monkeypatch.setattr(cutover_cli.rich_console, "print_plain", printed.append)
    args = argparse.Namespace(
        database_url="postgresql+asyncpg://operator:password@db/filomesa",
        environment="production",
        deployment="deployment-a",
        migration="migration-a",
        schema="schema-a",
        release="release-a",
        proof_json='{"ticket":"change-1"}',
    )

    assert CreateCutoverCommand().handle(args) is True
    assert printed == ['{"cutover_id":"cutover-1"}']


def test_create_cutover_command_reports_invalid_request(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.presentation.cli.db.cutover as cutover_cli

    printed: list[tuple[str, str]] = []

    def fake_print_error(message: str, *, title: str) -> None:
        printed.append((title, message))

    monkeypatch.setattr(cutover_cli.rich_console, "print_error", fake_print_error)
    args = argparse.Namespace(
        database_url="postgresql+asyncpg://db/filomesa",
        environment="production",
        deployment="deployment-a",
        migration="migration-a",
        schema="schema-a",
        release="release-a",
        proof_json="[]",
    )

    assert CreateCutoverCommand().handle(args) is False
    assert printed[0][0] == "Runtime Cutover Create Failed"


@pytest.mark.asyncio
async def test_create_helper_owns_database_manager_lifecycle(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.presentation.cli.db.cutover as cutover_cli

    calls: list[str] = []

    class CutoverJson:
        cutover = object()

    class FakeManager:
        engine = object()

        def __init__(self, database_url: str) -> None:
            assert database_url == "postgresql+asyncpg://operator@db/filomesa"
            calls.append("manager")

        async def close(self) -> None:
            calls.append("close")

    class FakeCreateUseCase:
        def __init__(self, uow: object) -> None:
            assert uow == "operator-uow"
            calls.append("usecase")

        async def execute(self, request: CreateRuntimeCutoverRequest) -> CutoverJson:
            assert request.proof == {"ticket": "change-1"}
            calls.append("execute")
            return CutoverJson()

    def fake_create_uow(manager: object) -> str:
        return "operator-uow"

    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"), "DatabaseManager", FakeManager
    )
    monkeypatch.setattr(cutover_cli, "_create_uow", fake_create_uow)
    monkeypatch.setattr(
        importlib.import_module("filomesa.usecase.operate_runtime_cutover"),
        "CreateRuntimeCutoverUseCase",
        FakeCreateUseCase,
    )
    request = CreateRuntimeCutoverRequest(
        environment_identity="production",
        deployment_identity="deployment-a",
        migration_identity="migration-a",
        schema_identity="schema-a",
        release_identity="release-a",
        proof={"ticket": "change-1"},
    )

    assert await cutover_cli._create("postgresql+asyncpg://operator@db/filomesa", request) is CutoverJson.cutover
    assert calls == ["manager", "usecase", "execute", "close"]


def test_advance_cutover_command_rejects_secret_bearing_migrate_proof(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.presentation.cli.db.cutover as cutover_cli

    monkeypatch.setenv(EnvVar.CUTOVER_EPOCH_TOKEN.value, "raw-epoch-token-" + "x" * 43)
    printed: list[tuple[str, str]] = []

    def fake_print_error(message: str, *, title: str) -> None:
        printed.append((title, message))

    monkeypatch.setattr(cutover_cli.rich_console, "print_error", fake_print_error)
    args = argparse.Namespace(
        database_url="postgresql+asyncpg://operator:database-password@db/filomesa",
        cutover_id=str(uuid.UUID("00000000-0000-0000-0000-000000000001")),
        transition=CutoverCommand.MIGRATE.value,
        proof_json='{"evidence":"operator database-password"}',
        preflight_nonce=None,
        artifact_digest=None,
        backup_identity=None,
        successor_deployment=None,
        successor_migration=None,
        successor_schema=None,
        successor_release=None,
        gateway_generation=None,
        close_intent_id=None,
        readback_proof=None,
        forward_fix_release=None,
        epoch_release="release-b",
        epoch_generation=2,
    )

    assert AdvanceCutoverCommand().handle(args) is False
    assert printed == [("Runtime Cutover Advance Failed", "proof must not contain operator secrets")]


def test_advance_cutover_command_handles_non_migrate_without_epoch_secret_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import filomesa.presentation.cli.db.cutover as cutover_cli

    class CutoverJson:
        def model_dump_json(self) -> str:
            return '{"state":"drained"}'

    captured_requests: list[AdvanceRuntimeCutoverRequest] = []
    printed: list[str] = []

    async def advance(database_url: str, request: AdvanceRuntimeCutoverRequest) -> CutoverJson:
        assert database_url == "postgresql+asyncpg://operator@db/filomesa"
        captured_requests.append(request)
        return CutoverJson()

    monkeypatch.setattr(cutover_cli, "_advance", advance)
    monkeypatch.setattr(cutover_cli.rich_console, "print_plain", printed.append)
    args = argparse.Namespace(
        database_url="postgresql+asyncpg://operator@db/filomesa",
        cutover_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        transition=CutoverCommand.CONFIRM_DRAIN.value,
        proof_json='{"evidence":"operator database-password"}',
        preflight_nonce=None,
        artifact_digest=None,
        backup_identity=None,
        successor_deployment=None,
        successor_migration=None,
        successor_schema=None,
        successor_release=None,
        gateway_generation=None,
        close_intent_id=None,
        readback_proof=None,
        forward_fix_release=None,
        epoch_release=None,
        epoch_generation=None,
    )

    assert AdvanceCutoverCommand().handle(args) is True
    assert captured_requests[0].command == CutoverCommand.CONFIRM_DRAIN
    assert captured_requests[0].write_epoch_id is None
    assert printed == ['{"state":"drained"}']


def test_successor_options_build_closed_successor_request() -> None:
    args = argparse.Namespace(
        successor_deployment="deployment-b",
        successor_migration="migration-b",
        successor_schema="schema-b",
        successor_release="release-b",
        proof_json='{"ticket":"change-2"}',
    )

    successor = AdvanceCutoverCommand()._successor(args)

    assert successor is not None
    assert successor.deployment_identity == "deployment-b"
    assert successor.migration_identity == "migration-b"
    assert successor.schema_identity == "schema-b"
    assert successor.release_identity == "release-b"
    assert successor.proof == {"ticket": "change-2"}


def test_migrate_epoch_material_prompts_when_env_var_is_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.presentation.cli.db.cutover as cutover_cli

    monkeypatch.delenv(EnvVar.CUTOVER_EPOCH_TOKEN.value, raising=False)

    def fake_getpass(prompt: str) -> str:
        return "prompt-token-" + "x" * 43

    monkeypatch.setattr(cutover_cli.getpass, "getpass", fake_getpass)
    args = argparse.Namespace(
        transition=CutoverCommand.MIGRATE.value,
        epoch_release="release-b",
        epoch_generation=2,
    )

    write_epoch_id, token_digest = AdvanceCutoverCommand()._epoch_material(args)

    assert isinstance(write_epoch_id, uuid.UUID)
    assert token_digest


def test_proof_must_be_an_object_and_cannot_embed_operator_secrets() -> None:
    with pytest.raises(AppException, match="proof must be a JSON object"):
        _proof("[]")

    proof = _proof('{"ticket":"change-1", "note":"token=secret-value"}')
    with pytest.raises(AppException, match="must not contain operator secrets"):
        _reject_secret_bearing_proof(proof, ("secret-value",))
