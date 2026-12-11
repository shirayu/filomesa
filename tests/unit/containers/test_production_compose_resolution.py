"""Regression coverage for the resolved production Compose service graph."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import tempfile
from argparse import ArgumentParser
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.factories import validate_json_object

REPO_ROOT = Path(__file__).resolve().parents[3]
PROD_COMPOSE = REPO_ROOT / "containers/prod/compose.yaml"
PROD_EXTERNAL_S3 = REPO_ROOT / "containers/prod/compose.external-s3.yaml"
SEAWEEDFS_SERVICES = {
    "seaweedfs-master",
    "seaweedfs-volume",
    "seaweedfs-filer",
    "seaweedfs-s3",
    "seaweedfs-s3-init",
}
EXPECTED_PROD_SERVICES = {
    "secret-bootstrap",
    "db",
    "seaweedfs-master",
    "seaweedfs-volume",
    "seaweedfs-filer",
    "seaweedfs-s3",
    "seaweedfs-s3-init",
    "runtime-epoch-recovery",
    "db-bootstrap",
    "setup-web",
    "phase-gateway",
    "app",
    "media-transform",
}
EXPECTED_EXTERNAL_S3_SERVICES = EXPECTED_PROD_SERVICES - SEAWEEDFS_SERVICES
EXPECTED_BUNDLED_DEPENDENCIES = {
    "secret-bootstrap": {},
    "db": {"secret-bootstrap": "service_completed_successfully"},
    "seaweedfs-master": {"secret-bootstrap": "service_completed_successfully"},
    "seaweedfs-volume": {"seaweedfs-master": "service_healthy"},
    "seaweedfs-filer": {
        "seaweedfs-master": "service_healthy",
        "seaweedfs-volume": "service_healthy",
    },
    "seaweedfs-s3": {"seaweedfs-filer": "service_healthy"},
    "seaweedfs-s3-init": {
        "seaweedfs-s3": "service_healthy",
        "db-bootstrap": "service_completed_successfully",
    },
    "runtime-epoch-recovery": {"db": "service_healthy"},
    "db-bootstrap": {"runtime-epoch-recovery": "service_completed_successfully"},
    "setup-web": {
        "db-bootstrap": "service_completed_successfully",
        "seaweedfs-s3-init": "service_completed_successfully",
    },
    "phase-gateway": {"setup-web": "service_started"},
    "app": {
        "setup-web": "service_completed_successfully",
        "media-transform": "service_healthy",
    },
    "media-transform": {},
}
EXPECTED_EXTERNAL_S3_DEPENDENCIES = {
    "secret-bootstrap": {},
    "db": {"secret-bootstrap": "service_completed_successfully"},
    "runtime-epoch-recovery": {"db": "service_healthy"},
    "db-bootstrap": {"runtime-epoch-recovery": "service_completed_successfully"},
    "setup-web": {"db-bootstrap": "service_completed_successfully"},
    "phase-gateway": {"setup-web": "service_started"},
    "app": {
        "setup-web": "service_completed_successfully",
        "media-transform": "service_healthy",
    },
    "media-transform": {},
}
EXPECTED_BUNDLED_VOLUMES = {
    "filomesa-provisioning-state",
    "filomesa-runtime-state",
    "filomesa-legacy-deployment-state",
    "filomesa-postgres-data",
    "filomesa-seaweedfs-master-data",
    "filomesa-seaweedfs-volume-data",
    "filomesa-seaweedfs-filer-data",
    "filomesa-seaweedfs-s3-scratch",
}
EXPECTED_EXTERNAL_S3_VOLUMES = {
    "filomesa-provisioning-state",
    "filomesa-runtime-state",
    "filomesa-legacy-deployment-state",
    "filomesa-postgres-data",
}


def _compose_command() -> list[str]:
    configured = os.environ.get("FILOMESA_COMPOSE_TEST_COMMAND")
    command = shlex.split(configured) if configured else ["docker", "compose"]
    if not command or shutil.which(command[0]) is None:
        pytest.skip(f"Compose CLI is unavailable: {command!r}")
    return command


def _resolve_config(
    *,
    external_s3: bool,
    project_name: str,
    storage_dir: Path | None = None,
    extra_environment: dict[str, str] | None = None,
) -> dict[str, Any]:
    command = [*_compose_command(), "-p", project_name, "-f", str(PROD_COMPOSE)]
    if external_s3:
        command.extend(["-f", str(PROD_EXTERNAL_S3)])
    command.extend(["config", "--format", "json"])

    environment = os.environ.copy()
    for name in tuple(environment):
        if name.startswith("FILOMESA_") or name.startswith("COMPOSE_"):
            environment.pop(name)
    environment["FILOMESA_BUILD_REVISION"] = "compose-contract-fixture"
    if storage_dir is not None:
        environment["FILOMESA_STORAGE_CONFIG_DIR"] = str(storage_dir)
    environment.update(extra_environment or {})

    result = subprocess.run(
        command,
        cwd=REPO_ROOT,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return validate_json_object(json.loads(result.stdout))


def _dependency_conditions(services: dict[str, Any]) -> dict[str, dict[str, str]]:
    dependencies: dict[str, dict[str, str]] = {}
    for service_name, service_value in services.items():
        service = validate_json_object(service_value)
        configured_dependencies = validate_json_object(service.get("depends_on", {}))
        dependencies[service_name] = {
            dependency: str(validate_json_object(settings)["condition"])
            for dependency, settings in configured_dependencies.items()
        }
    return dependencies


def test_bundled_production_compose_resolves_to_independent_service_contract() -> None:
    payload = _resolve_config(external_s3=False, project_name="prod-compose-contract")
    services = validate_json_object(payload["services"])
    volumes = validate_json_object(payload["volumes"])

    assert set(services) == EXPECTED_PROD_SERVICES
    assert _dependency_conditions(services) == EXPECTED_BUNDLED_DEPENDENCIES
    assert set(volumes) == EXPECTED_BUNDLED_VOLUMES
    assert all("profiles" not in validate_json_object(services[name]) for name in SEAWEEDFS_SERVICES)

    app = validate_json_object(services["app"])
    app_environment = validate_json_object(app["environment"])
    assert app_environment["FILOMESA_STORAGE__ENDPOINT_URL"] == "http://seaweedfs-s3:8333"
    assert "FILOMESA_STORAGE_CONFIG_FILE" not in app_environment
    assert app_environment["FILOMESA_MEDIA_TRANSFORM_ENDPOINT"] == "http://media-transform:41001"
    assert app["read_only"] is True
    assert app["security_opt"] == ["no-new-privileges:true"]
    transform = validate_json_object(services["media-transform"])
    transform_environment = validate_json_object(transform.get("environment", {}))
    assert "ports" not in transform
    assert "volumes" not in transform
    assert transform_environment == {}
    assert set(transform["networks"]) == {"media-transform"}
    assert set(app["networks"]) == {"default", "media-transform"}
    assert transform["mem_limit"] in {"3g", "3221225472", 3221225472}
    assert transform["cpus"] == 2.0
    assert app["mem_limit"] in {"2g", "2147483648", 2147483648}
    assert app["cpus"] == 2.0
    network = validate_json_object(payload["networks"])
    assert validate_json_object(network["media-transform"])["internal"] is True


def test_production_compose_hsts_is_off_by_default_and_follows_the_operator_variable() -> None:
    default_payload = _resolve_config(external_s3=False, project_name="prod-compose-hsts-default")
    enabled_payload = _resolve_config(
        external_s3=False,
        project_name="prod-compose-hsts-enabled",
        extra_environment={"FILOMESA_SECURITY_HEADERS__HSTS_ENABLED": "true"},
    )

    def app_hsts(payload: dict[str, Any]) -> object:
        app = validate_json_object(validate_json_object(payload["services"])["app"])
        return validate_json_object(app["environment"])["FILOMESA_SECURITY_HEADERS__HSTS_ENABLED"]

    assert app_hsts(default_payload) == "false"
    assert app_hsts(enabled_payload) == "true"


def test_external_s3_resolves_without_bundled_storage_or_its_dependencies() -> None:
    with tempfile.TemporaryDirectory(prefix="filomesa-storage-config-") as storage_config:
        config_directory = Path(storage_config).resolve()
        payload = _resolve_config(
            external_s3=True,
            project_name="prod-external-s3-contract",
            storage_dir=config_directory,
        )
    services = validate_json_object(payload["services"])
    volumes = validate_json_object(payload["volumes"])

    assert set(services) == EXPECTED_EXTERNAL_S3_SERVICES
    assert _dependency_conditions(services) == EXPECTED_EXTERNAL_S3_DEPENDENCIES
    assert set(volumes) == EXPECTED_EXTERNAL_S3_VOLUMES
    assert not (set(services) & SEAWEEDFS_SERVICES)

    app = validate_json_object(services["app"])
    app_environment = validate_json_object(app["environment"])
    app_volumes = app["volumes"]
    assert app_environment["FILOMESA_STORAGE_CONFIG_FILE"] == "/run/filomesa-storage/storage.toml"
    assert "FILOMESA_STORAGE__ENDPOINT_URL" not in app_environment
    assert "FILOMESA_STORAGE__ACCESS_KEY_ID_FILE" not in app_environment
    assert "FILOMESA_STORAGE__SECRET_ACCESS_KEY_FILE" not in app_environment
    storage_mounts = [
        validate_json_object(volume)
        for volume in app_volumes
        if validate_json_object(volume).get("target") == "/run/filomesa-storage"
    ]
    assert len(storage_mounts) == 1
    assert storage_mounts[0]["type"] == "bind"
    assert storage_mounts[0]["read_only"] is True
    assert storage_mounts[0]["source"] == str(config_directory)


def test_operator_cli_default_url_file_lives_under_compose_provisioning_database_root() -> None:
    from filomesa.presentation.cli.db.users import ResetUserPasswordCommand

    lines = [line.strip() for line in PROD_COMPOSE.read_text(encoding="utf-8").splitlines()]
    root = lines[lines.index("- --provisioning-database-root") + 1].removeprefix("- ")
    parser = ArgumentParser()
    ResetUserPasswordCommand().add_arguments(parser)

    default = parser.parse_args(["admin"]).operator_database_url_file

    assert default.is_relative_to(Path(root))


def test_python_healthchecks_run_through_a_shell_so_one_argument_survives_podman() -> None:
    # Podman's Docker-compatible API splits CMD-form arguments on whitespace, which truncated
    # `python3 -c "<code>"` to `python3 -c from` and kept media-transform unhealthy.
    payload = yaml.safe_load(PROD_COMPOSE.read_text(encoding="utf-8"))
    checked: dict[str, list[str]] = {}
    for name, service in payload["services"].items():
        test = service.get("healthcheck", {}).get("test")
        if test is not None and any("python3 -c" in part for part in test):
            checked[name] = test

    assert set(checked) == {"phase-gateway", "app", "media-transform"}
    assert all(test[0] == "CMD-SHELL" and len(test) == 2 for test in checked.values())


def test_storage_provisioning_does_not_run_alongside_database_bootstrap() -> None:
    # Rootless Podman briefly stops answering DNS while sibling containers start or stop; running the two
    # one-shot services concurrently made db-bootstrap fail name resolution in about 3 of 20 setups.
    payload = yaml.safe_load(PROD_COMPOSE.read_text(encoding="utf-8"))
    dependencies = payload["services"]["seaweedfs-s3-init"]["depends_on"]

    assert dependencies["db-bootstrap"] == {"condition": "service_completed_successfully"}
