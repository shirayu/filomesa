"""Runtime cutover CLI parsing checks."""

import argparse

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand
from filomesa.presentation.cli.db.cutover import (
    AdvanceCutoverCommand,
    _database_url_secrets,
    _print_error,
)
from filomesa.presentation.cli.main import CLI
from filomesa.presentation.constants import EnvVar
from filomesa.usecase.operate_runtime_cutover import AdvanceRuntimeCutoverRequest


def test_cutover_create_is_registered_as_database_command() -> None:
    args = (
        CLI()
        .create_parser()
        .parse_args(
            [
                "db",
                "cutover",
                "create",
                "--environment",
                "production",
                "--deployment",
                "deployment-a",
                "--migration",
                "migration-15",
                "--schema",
                "schema-15",
                "--release",
                "release-a",
                "--proof-json",
                '{"ticket":"change-1"}',
            ]
        )
    )

    assert args.requires_database
    assert args.environment == "production"


def test_cutover_advance_uses_closed_command_choices() -> None:
    parser = CLI().create_parser()

    with pytest.raises(SystemExit):
        parser.parse_args(
            [
                "db",
                "cutover",
                "advance",
                "00000000-0000-0000-0000-000000000001",
                "unknown-transition",
                "--proof-json",
                "{}",
            ]
        )

    args = parser.parse_args(
        [
            "db",
            "cutover",
            "advance",
            "00000000-0000-0000-0000-000000000001",
            CutoverCommand.CONFIRM_QUIESCENCE.value,
            "--proof-json",
            "{}",
        ]
    )
    assert args.transition == CutoverCommand.CONFIRM_QUIESCENCE.value


def test_advance_traffic_and_forward_fix_options_parse_into_request_fields() -> None:
    """The new --gateway-generation/--close-intent-id/--readback-proof/--forward-fix-release
    CLI args must parse end-to-end into the matching AdvanceRuntimeCutoverRequest fields,
    the same way AdvanceCutoverCommand.handle() builds the request from parsed args."""
    args = (
        CLI()
        .create_parser()
        .parse_args(
            [
                "db",
                "cutover",
                "advance",
                "00000000-0000-0000-0000-000000000001",
                CutoverCommand.BEGIN_OPEN_TRAFFIC.value,
                "--proof-json",
                "{}",
                "--gateway-generation",
                "gateway-gen-1",
                "--close-intent-id",
                "close-intent-1",
                "--readback-proof",
                "gateway-gen-1",
                "--forward-fix-release",
                "release-b",
            ]
        )
    )

    assert args.gateway_generation == "gateway-gen-1"
    assert args.close_intent_id == "close-intent-1"
    assert args.readback_proof == "gateway-gen-1"
    assert args.forward_fix_release == "release-b"

    request = AdvanceRuntimeCutoverRequest(
        cutover_id=args.cutover_id,
        command=args.transition,
        proof={},
        preflight_nonce=args.preflight_nonce,
        artifact_digest=args.artifact_digest,
        backup_identity=args.backup_identity,
        successor=AdvanceCutoverCommand()._successor(args),
        gateway_generation=args.gateway_generation,
        close_intent_id=args.close_intent_id,
        readback_proof=args.readback_proof,
        forward_fix_release_identity=args.forward_fix_release,
    )
    assert request.gateway_generation == "gateway-gen-1"
    assert request.close_intent_id == "close-intent-1"
    assert request.readback_proof == "gateway-gen-1"
    assert request.forward_fix_release_identity == "release-b"


def test_advance_traffic_and_forward_fix_options_default_to_none() -> None:
    """When the new options are omitted, the parsed args and constructed request must
    carry None, not e.g. empty strings, so the use case's `is None` guards fire correctly."""
    args = (
        CLI()
        .create_parser()
        .parse_args(
            [
                "db",
                "cutover",
                "advance",
                "00000000-0000-0000-0000-000000000001",
                CutoverCommand.CONFIRM_QUIESCENCE.value,
                "--proof-json",
                "{}",
            ]
        )
    )

    assert args.gateway_generation is None
    assert args.close_intent_id is None
    assert args.readback_proof is None
    assert args.forward_fix_release is None

    request = AdvanceRuntimeCutoverRequest(
        cutover_id=args.cutover_id,
        command=args.transition,
        proof={},
        preflight_nonce=args.preflight_nonce,
        artifact_digest=args.artifact_digest,
        backup_identity=args.backup_identity,
        successor=AdvanceCutoverCommand()._successor(args),
        gateway_generation=args.gateway_generation,
        close_intent_id=args.close_intent_id,
        readback_proof=args.readback_proof,
        forward_fix_release_identity=args.forward_fix_release,
    )
    assert request.gateway_generation is None
    assert request.close_intent_id is None
    assert request.readback_proof is None
    assert request.forward_fix_release_identity is None


def test_successor_options_are_all_or_nothing() -> None:
    args = (
        CLI()
        .create_parser()
        .parse_args(
            [
                "db",
                "cutover",
                "advance",
                "00000000-0000-0000-0000-000000000001",
                CutoverCommand.CREATE_SUCCESSOR_CUTOVER.value,
                "--proof-json",
                "{}",
                "--successor-deployment",
                "deployment-b",
            ]
        )
    )

    with pytest.raises(AppException, match="all successor"):
        AdvanceCutoverCommand()._successor(args)


def test_migrate_epoch_material_from_env_var_never_carries_raw_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """The raw token must never reach the request -- only the derived, non-secret
    write_epoch_id/token_digest may. This is the negative check for cutover.cli-secret-nondisclosure
    at the CLI boundary: the raw token string must not appear anywhere in the derived
    material's repr/str, and only the digest crosses into use case input."""
    raw_token = "super-secret-raw-token-value-" + "x" * 43
    monkeypatch.setenv(EnvVar.CUTOVER_EPOCH_TOKEN.value, raw_token)
    args = argparse.Namespace(
        transition=CutoverCommand.MIGRATE.value,
        epoch_release="release-b",
        epoch_generation=2,
    )
    write_epoch_id, token_digest = AdvanceCutoverCommand()._epoch_material(args)
    assert write_epoch_id is not None
    assert token_digest is not None
    assert raw_token not in token_digest
    assert raw_token not in repr(write_epoch_id)


def test_migrate_epoch_material_requires_non_empty_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(EnvVar.CUTOVER_EPOCH_TOKEN.value, "")
    args = argparse.Namespace(
        transition=CutoverCommand.MIGRATE.value,
        epoch_release="release-b",
        epoch_generation=2,
    )
    with pytest.raises(AppException, match="non-empty epoch token"):
        AdvanceCutoverCommand()._epoch_material(args)


def test_migrate_epoch_material_requires_release_and_generation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(EnvVar.CUTOVER_EPOCH_TOKEN.value, "some-raw-token")
    args = argparse.Namespace(
        transition=CutoverCommand.MIGRATE.value,
        epoch_release=None,
        epoch_generation=None,
    )
    with pytest.raises(AppException, match="epoch-release"):
        AdvanceCutoverCommand()._epoch_material(args)


def test_non_migrate_transition_skips_epoch_material() -> None:
    args = argparse.Namespace(
        transition=CutoverCommand.CONFIRM_QUIESCENCE.value,
        epoch_release=None,
        epoch_generation=None,
    )
    assert AdvanceCutoverCommand()._epoch_material(args) == (None, None)


@pytest.mark.parametrize(
    ("database_url", "expected"),
    [
        ("postgresql+asyncpg://db/filomesa", ()),
        ("postgresql+asyncpg://operator@db/filomesa", ("operator",)),
        ("postgresql+asyncpg://operator:password@db/filomesa", ("operator", "password")),
    ],
)
def test_database_url_secret_inventory_only_returns_credentials(
    database_url: str,
    expected: tuple[str, ...],
) -> None:
    assert _database_url_secrets(database_url) == expected


def test_database_url_secret_inventory_ignores_non_url_value() -> None:
    assert _database_url_secrets("not-a-url") == ()


def test_print_error_routes_validation_errors_to_plain_console(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.presentation.cli.db.cutover as cutover_cli

    printed: list[tuple[str, str]] = []

    def fake_print_error(message: str, *, title: str) -> None:
        printed.append((title, message))

    monkeypatch.setattr(cutover_cli.rich_console, "print_error", fake_print_error)

    _print_error(ValueError("invalid proof"), title="Cutover Failed")

    assert printed == [("Cutover Failed", "invalid proof")]
