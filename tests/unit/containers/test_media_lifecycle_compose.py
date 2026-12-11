"""Tests for storage ownership in Compose files."""

from __future__ import annotations

from pathlib import Path
from typing import Any, TypeGuard

import yaml

from tests.factories import validate_json_object

DEV_COMPOSE = Path("containers/dev/compose.yaml")
DEV_PODMAN_OVERLAY = Path("containers/dev/compose.podman.yaml")
# Independent fixture: Podman-only services and keys owned by the overlay.
PODMAN_KEEP_ID_SERVICES = ("secret-bootstrap", "dev", "seaweedfs-s3-init", "db-bootstrap", "runtime-epoch-recovery")
CI_WORKFLOW = Path(".github/workflows/ci.yml")
CI_START_SEAWEEDFS_SCRIPT = Path("scripts/tools/github/ci_start_seaweedfs.sh")
PROD_BASE = Path("containers/prod/compose.yaml")
PROD_EXTERNAL_S3 = Path("containers/prod/compose.external-s3.yaml")
SEAWEEDFS_SERVICES = {
    "seaweedfs-master",
    "seaweedfs-volume",
    "seaweedfs-filer",
    "seaweedfs-s3",
    "seaweedfs-s3-init",
}


def _is_mapping(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def test_dev_compose_configures_pending_media_lifecycle() -> None:
    services = _load_services(DEV_COMPOSE)
    assert "secret-bootstrap" in services
    assert services["secret-bootstrap"]["command"] == ["/bin/sh", "/usr/local/bin/bootstrap_dev_secrets"]
    assert "db-bootstrap" in services
    assert "provision-capability-logins" in services["db-bootstrap"]["command"][2]
    assert "--initialize-if-empty" in services["db-bootstrap"]["command"][2]
    assert services["db-bootstrap"]["command"][2].count("filomesa db provision \\") == 1
    assert services["dev"]["depends_on"]["db-bootstrap"]["condition"] == "service_completed_successfully"
    _assert_lifecycle_init_service(services)
    _assert_runtime_environment(services["dev"])


def test_prod_phase_gateway_uses_explicit_proxy_peer_with_loopback_default() -> None:
    service = _load_services(PROD_BASE)["phase-gateway"]

    assert service["environment"]["FORWARDED_ALLOW_IPS"] == "${FILOMESA_PROXY_PEER:-127.0.0.1,::1}"


def test_dev_base_compose_has_no_podman_specific_keys() -> None:
    for name, service in _load_services(DEV_COMPOSE).items():
        assert "userns_mode" not in service, name


def test_dev_podman_overlay_owns_keep_id_and_selinux_relabel() -> None:
    services = _load_services(DEV_PODMAN_OVERLAY)

    assert set(services) == set(PODMAN_KEEP_ID_SERVICES)
    for name in PODMAN_KEEP_ID_SERVICES:
        assert services[name]["userns_mode"] == "keep-id"
    repo_mount = services["dev"]["volumes"][0]
    assert repo_mount["target"] == "/repo"
    assert repo_mount["bind"] == {"selinux": "z"}


def test_dev_secret_bootstrap_exports_the_operator_url_file_for_setup() -> None:
    source = Path("containers/dev/bootstrap_dev_secrets.sh").read_text(encoding="utf-8")

    assert "FILOMESA_DATABASE_OPERATOR_URL_FILE=$provisioning_database_root/operator/database-url" in source
    assert "FILOMESA_DATABASE_RUNTIME_URL_FILE=$runtime_database_root/runtime/database-url" in source
    assert "write_export_from_file FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN " not in source


def test_dev_compose_uses_postgres_19() -> None:
    payload = _load_payload(DEV_COMPOSE)
    services = validate_json_object(payload["services"])
    volumes = validate_json_object(payload["volumes"])
    _assert_postgres_19_db_service(services["db"])
    assert "filomesa-postgres-19-data" in volumes
    assert "filomesa-postgres-data" not in volumes


def test_dev_compose_stabilizes_the_cutover_home_volume_name() -> None:
    payload = _load_payload(DEV_COMPOSE)
    volumes = validate_json_object(payload["volumes"])

    assert volumes["filomesa-home"] == {"name": "dev-filomesa_filomesa-home"}


def test_ci_storage_credentials_come_from_the_deployment_state_volume() -> None:
    payload: Any = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
    jobs = validate_json_object(payload["jobs"])

    for job_name in ("test-backend", "build-and-test-e2e"):
        job = validate_json_object(jobs[job_name])
        environment = validate_json_object(job["env"])
        assert "FILOMESA_STORAGE__ACCESS_KEY_ID" not in environment
        assert "FILOMESA_STORAGE__SECRET_ACCESS_KEY" not in environment
        assert "SEAWEEDFS_ACCESS_KEY" not in environment
        assert "SEAWEEDFS_SECRET_KEY" not in environment

        steps = job["steps"]
        start_storage = next(step for step in steps if step.get("name") == "Start SeaweedFS")
        assert str(start_storage["run"]).startswith(CI_START_SEAWEEDFS_SCRIPT.as_posix())

    script = CI_START_SEAWEEDFS_SCRIPT.read_text(encoding="utf-8")
    assert (
        'storage_access_key="$(docker exec "$s3_container" cat /run/filomesa/secrets/storage-access-key-id)"' in script
    )
    assert (
        'storage_secret_key="$(docker exec "$s3_container" cat /run/filomesa/secrets/storage-secret-access-key)"'
        in script
    )
    assert '>> "$GITHUB_ENV"' in script


def test_seaweedfs_services_bind_container_interfaces_for_all_compose_runtimes() -> None:
    for compose_path in (DEV_COMPOSE, PROD_BASE):
        services = _load_services(compose_path)
        for name in SEAWEEDFS_SERVICES - {"seaweedfs-s3-init"}:
            assert "-ip.bind=0.0.0.0" in str(services[name])


def test_s3_gateways_use_an_explicit_named_scratch_volume() -> None:
    for compose_path in (DEV_COMPOSE, PROD_BASE):
        service = _load_services(compose_path)["seaweedfs-s3"]
        assert "filomesa-seaweedfs-s3-scratch:/data" in service["volumes"]


def test_production_compose_is_the_bundled_storage_standard() -> None:
    payload = _load_payload(PROD_BASE)
    services = validate_json_object(payload["services"])
    volumes = validate_json_object(payload["volumes"])

    assert payload["name"] == "filomesa"
    assert SEAWEEDFS_SERVICES <= services.keys()
    assert {"secret-bootstrap", "db-bootstrap", "setup-web", "phase-gateway", "app"} <= services.keys()
    assert all("container_name" not in service for service in services.values())
    assert "setup-web" in services["app"]["depends_on"]
    assert "seaweedfs-s3-init" in services["setup-web"]["depends_on"]
    assert "filomesa-runtime-state:/run/filomesa:ro" in services["app"]["volumes"]
    assert set(volumes) == {
        "filomesa-provisioning-state",
        "filomesa-runtime-state",
        "filomesa-legacy-deployment-state",
        "filomesa-postgres-data",
        "filomesa-seaweedfs-master-data",
        "filomesa-seaweedfs-volume-data",
        "filomesa-seaweedfs-filer-data",
        "filomesa-seaweedfs-s3-scratch",
    }
    assert set(services["secret-bootstrap"]["volumes"]) == {
        "filomesa-provisioning-state:/run/filomesa-provisioning",
        "filomesa-runtime-state:/run/filomesa",
    }
    assert services["db"]["volumes"][-1] == "filomesa-provisioning-state:/run/filomesa-provisioning:ro"
    assert services["db-bootstrap"]["depends_on"] == {
        "runtime-epoch-recovery": {"condition": "service_completed_successfully"}
    }
    assert services["db-bootstrap"]["volumes"] == [
        "filomesa-provisioning-state:/run/filomesa-provisioning:ro",
        "filomesa-runtime-state:/run/filomesa:ro",
    ]
    assert all(
        "filomesa-runtime-state:/run/filomesa:ro" in services[name]["volumes"]
        for name in ("seaweedfs-s3", "seaweedfs-s3-init", "setup-web", "app")
    )
    assert all(
        not any("filomesa-provisioning-state" in volume for volume in services[name]["volumes"])
        for name in ("setup-web", "app")
    )
    assert "ports" not in services["setup-web"]
    assert "ports" not in services["app"]
    assert services["phase-gateway"]["ports"] == ["${FILOMESA_BIND_ADDRESS:-127.0.0.1}:${FILOMESA_PORT:-26100}:41000"]
    assert services["phase-gateway"]["depends_on"]["setup-web"]["condition"] == "service_started"
    assert all("build" in services[name] for name in ("db-bootstrap", "setup-web", "phase-gateway", "app"))


def test_production_secret_bootstrap_uses_application_contract() -> None:
    service: Any = _load_services(PROD_BASE)["secret-bootstrap"]

    assert service["command"] == [
        "filomesa",
        "bootstrap",
        "compose-secrets",
        "--provisioning-bundle",
        "/run/filomesa-provisioning/secrets",
        "--runtime-bundle",
        "/run/filomesa/secrets",
        "--provisioning-database-root",
        "/run/filomesa-provisioning/database",
        "--runtime-database-root",
        "/run/filomesa/database",
    ]


def test_production_runtime_epoch_recovery_precedes_database_bootstrap_with_readonly_legacy_state() -> None:
    service: Any = _load_services(PROD_BASE)["runtime-epoch-recovery"]

    assert service["command"][:3] == ["filomesa", "bootstrap", "runtime-epoch"]
    assert service["depends_on"] == {"db": {"condition": "service_healthy"}}
    assert set(service["volumes"]) == {
        "filomesa-provisioning-state:/run/filomesa-provisioning:ro",
        "filomesa-runtime-state:/run/filomesa",
        "filomesa-legacy-deployment-state:/run/filomesa-legacy:ro",
    }
    volumes = _load_payload(PROD_BASE)["volumes"]
    assert volumes["filomesa-legacy-deployment-state"]["name"] == "filomesa_filomesa-deployment-state"


def test_dev_runtime_epoch_recovery_precedes_database_bootstrap_with_readonly_legacy_state() -> None:
    services = _load_services(DEV_COMPOSE)
    service: Any = services["runtime-epoch-recovery"]

    assert service["command"][:3] == ["filomesa", "bootstrap", "runtime-epoch"]
    assert service["depends_on"] == {"db": {"condition": "service_healthy"}}
    assert set(service["volumes"]) == {
        "filomesa-provisioning-state:/run/filomesa-provisioning:ro",
        "filomesa-runtime-state:/run/filomesa",
        "filomesa-legacy-deployment-state:/run/filomesa-legacy:ro",
    }
    assert services["db-bootstrap"]["depends_on"] == {
        "runtime-epoch-recovery": {"condition": "service_completed_successfully"}
    }
    volumes = _load_payload(DEV_COMPOSE)["volumes"]
    assert volumes["filomesa-legacy-deployment-state"]["name"] == "dev-filomesa_filomesa-deployment-state"


def test_production_database_bootstrap_is_non_interactive() -> None:
    service: Any = _load_services(PROD_BASE)["db-bootstrap"]

    assert "--non-interactive" in service["command"][2]
    assert "--initialize-if-empty" in service["command"][2]
    assert "provision-capability-logins" in service["command"][2]
    assert "--operator-url-file /run/filomesa-provisioning/database/operator/database-url" in service["command"][2]
    assert "environment" not in service or "FILOMESA_DATABASE_URL_FILE" not in _environment_map(service)


def test_prod_base_uses_postgres_19() -> None:
    payload = _load_payload(PROD_BASE)
    services = validate_json_object(payload["services"])
    volumes = validate_json_object(payload["volumes"])
    _assert_postgres_19_db_service(services["db"])
    assert "filomesa-postgres-data" in volumes


def test_root_seaweedfs_initializes_before_app() -> None:
    services = _load_services(PROD_BASE)
    _assert_lifecycle_init_service(services)
    app: Any = services["app"]
    assert services["setup-web"]["depends_on"]["seaweedfs-s3-init"]["condition"] == "service_completed_successfully"
    assert app["depends_on"]["setup-web"]["condition"] == "service_completed_successfully"
    assert services["phase-gateway"]["depends_on"]["setup-web"]["condition"] == "service_started"


def test_prod_external_s3_overlay_has_no_seaweedfs_resources() -> None:
    payload = _load_payload(PROD_EXTERNAL_S3)
    services = validate_json_object(payload["services"])

    assert SEAWEEDFS_SERVICES <= services.keys()
    assert all(
        service.get("profiles") == ["bundled"] for name, service in services.items() if name in SEAWEEDFS_SERVICES
    )
    assert "FILOMESA_STORAGE_CONFIG_FILE" in str(services["app"]["environment"])
    assert "FILOMESA_STORAGE_CONFIG_DIR" in str(services["app"]["volumes"])
    assert "setup-web" in services["app"]["depends_on"]


def test_root_compose_has_only_file_based_runtime_secrets() -> None:
    services = _load_services(PROD_BASE)
    environment = _environment_map(services["app"])

    assert all("PASSWORD" not in key or key.endswith("_FILE") for key in environment)
    assert all("PEPPER" not in key or key.endswith("_FILE") for key in environment)
    assert all("TOKEN" not in key or key.endswith("_FILE") for key in environment)
    assert "FILOMESA_DATABASE_PROVISIONING_URL" not in environment
    assert "FILOMESA_DATABASE_URL" not in environment
    assert environment["FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER_FILE"] == (
        "/run/filomesa/secrets/auth-refresh-token-hash-pepper"
    )
    assert environment["FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER_FILE"] == (
        "/run/filomesa/secrets/auth-session-token-hash-pepper"
    )
    assert environment["FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE"] == (
        "/run/filomesa/secrets/runtime-write-epoch-token"
    )
    assert environment["FILOMESA_STORAGE__ACCESS_KEY_ID_FILE"] == ("/run/filomesa/secrets/storage-access-key-id")
    assert environment["FILOMESA_STORAGE__SECRET_ACCESS_KEY_FILE"] == (
        "/run/filomesa/secrets/storage-secret-access-key"
    )


def test_compose_keeps_runtime_and_provisioning_database_credentials_separate() -> None:
    dev: Any = _load_services(DEV_COMPOSE)["dev"]
    prod_app: Any = _load_services(PROD_BASE)["app"]

    dev_environment = _environment_map(dev)
    prod_environment = _environment_map(prod_app)

    assert "FILOMESA_DATABASE_URL" not in dev_environment
    assert "FILOMESA_DATABASE_PROVISIONING_URL" not in dev_environment
    assert "FILOMESA_DATABASE_PROVISIONING_URL" not in prod_environment
    assert "FILOMESA_DATABASE_RUNTIME_LOGIN" not in prod_environment
    assert "FILOMESA_DATABASE_RUNTIME_PASSWORD" not in prod_environment
    assert prod_environment["FILOMESA_DATABASE_URL_FILE"] == "/run/filomesa/database/runtime/database-url"


def test_dev_runtime_secrets_are_owned_by_deployment_state() -> None:
    services = _load_services(DEV_COMPOSE)
    dev: Any = services["dev"]
    environment = _environment_map(dev)

    assert "filomesa-provisioning-state:/run/filomesa-provisioning:ro" in dev["volumes"]
    assert "filomesa-runtime-state:/run/filomesa:ro" in dev["volumes"]
    assert all("PEPPER" not in key for key in environment)
    assert all("EPOCH_TOKEN" not in key for key in environment)
    assert all("DATABASE_URL" not in key for key in environment)


def _load_payload(path: Path) -> dict[str, Any]:
    content = path.read_text()
    if path == PROD_EXTERNAL_S3:
        content = content.replace("!override", "")
    return validate_json_object(yaml.safe_load(content))


def _load_services(path: Path) -> dict[str, Any]:
    payload = _load_payload(path)
    return validate_json_object(payload["services"])


def _environment_map(service: Any) -> dict[str, str]:
    environment: dict[str, str] | list[str] = service["environment"]
    if isinstance(environment, dict):
        return environment
    return dict(item.split("=", 1) for item in environment)


def _assert_lifecycle_init_service(services: dict[str, Any]) -> None:
    service: Any = services["seaweedfs-s3-init"]
    assert service["image"] == services["db-bootstrap"]["image"]
    assert service["command"] == ["filomesa", "storage", "provision"]
    assert service["build"]["dockerfile"] == "containers/prod/Dockerfile"
    assert service["depends_on"]["seaweedfs-s3"]["condition"] == "service_healthy"
    if "volumes" in service:
        assert service["volumes"] == ["filomesa-runtime-state:/run/filomesa:ro"]


def _assert_postgres_19_db_service(service: Any) -> None:
    image: str = service["image"]
    assert image.startswith("postgres:19.")
    assert image.endswith("-alpine")
    volumes: dict[str, Any] | list[Any] = service["volumes"]
    if isinstance(volumes, dict) or any(isinstance(entry, dict) for entry in volumes):
        entries = volumes.values() if isinstance(volumes, dict) else volumes
        targets: set[str] = set()
        for value in entries:
            if _is_mapping(value) and "target" in value:
                targets.add(str(value["target"]))
        assert "/var/lib/postgresql" in targets
        assert "/var/lib/postgresql/data" not in targets
    else:
        assert any(entry.endswith(":/var/lib/postgresql") for entry in volumes)
        assert not any(entry.endswith(":/var/lib/postgresql/data") for entry in volumes)


def _assert_runtime_environment(service: Any) -> None:
    environment: list[str] = service["environment"]
    required_prefixes = (
        "FILOMESA_API__HOST=",
        "FILOMESA_API__PORT=",
        "FILOMESA_AUTH__COOKIE_SECURE=",
        "FILOMESA_AUTH__COOKIE_SAME_SITE=",
        "FILOMESA_AUTH__REFRESH_TOKEN_EXPIRE_SECONDS=",
        "FILOMESA_SECURITY_HEADERS__ALLOW_INSECURE_MEDIA_HTTP=",
        "FILOMESA_WORKFLOW_PRESETS_DIR=",
        "FILOMESA_STORAGE__BUCKET=",
    )
    for prefix in required_prefixes:
        assert any(item.startswith(prefix) for item in environment)
