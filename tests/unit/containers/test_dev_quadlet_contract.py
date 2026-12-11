"""Contract checks for the optional Podman Quadlet development stack."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeGuard

import pytest
import yaml

from scripts.tools.install_dev_quadlet import install
from tests.factories import validate_json_array, validate_json_object

REPO_ROOT = Path(__file__).resolve().parents[3]
COMPOSE_FILE = REPO_ROOT / "containers/dev/compose.yaml"
QUADLET_DIR = REPO_ROOT / "containers/dev/quadlet"
CONTRACT_FIXTURE = REPO_ROOT / "tests/fixtures/containers/dev_quadlet_contract.json"
DATABASE_BOOTSTRAP = QUADLET_DIR / "bootstrap_dev_database.sh"


def _read_contract() -> dict[str, Any]:
    return validate_json_object(json.loads(CONTRACT_FIXTURE.read_text(encoding="utf-8")))


def _read_compose() -> dict[str, Any]:
    return validate_json_object(yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8")))


def _is_mapping(value: object) -> TypeGuard[dict[str, Any]]:
    return isinstance(value, dict)


def _is_array(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _read_unit(path: Path) -> dict[str, dict[str, list[str]]]:
    sections: dict[str, dict[str, list[str]]] = {}
    current_section = ""
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            current_section = line[1:-1]
            sections.setdefault(current_section, {})
            continue
        key, separator, value = line.partition("=")
        assert separator, f"Expected a key/value entry in {path}: {raw_line}"
        sections.setdefault(current_section, {}).setdefault(key, []).append(value)
    return sections


def _compose_environment_keys(environment: object) -> set[str]:
    if _is_mapping(environment):
        return {str(key) for key in environment}
    if _is_array(environment):
        return {str(item).partition("=")[0] for item in environment}
    return set()


def _compose_named_volumes(service: dict[str, Any]) -> set[tuple[str, str, str]]:
    mounts: set[tuple[str, str, str]] = set()
    raw_volumes = validate_json_array(service.get("volumes", []))
    for volume in raw_volumes:
        if isinstance(volume, str):
            source, _, remainder = volume.partition(":")
            if not remainder:
                continue
            destination, _, options = remainder.partition(":")
            if source.startswith((".", "/")):
                continue
            mounts.add((source, destination.rstrip("/"), "ro" if "ro" in options.split(",") else "rw"))
        elif _is_mapping(volume):
            typed_volume = volume
            if typed_volume.get("type") != "volume":
                continue
            source = str(typed_volume["source"])
            destination = str(typed_volume["target"])
            mode = "ro" if typed_volume.get("read_only") else "rw"
            mounts.add((source, destination, mode))
    return mounts


def _quadlet_named_volumes(unit: dict[str, dict[str, list[str]]]) -> set[tuple[str, str, str]]:
    mounts: set[tuple[str, str, str]] = set()
    for raw_volume in unit.get("Container", {}).get("Volume", []):
        source, destination, *options = raw_volume.split(":")
        if not source.endswith(".volume"):
            continue
        mode = "ro" if "ro" in options else "rw"
        mounts.add((source, destination, mode))
    return mounts


def _quadlet_image_for_compose(image: str) -> str:
    first_component, separator, _ = image.partition("/")
    has_registry = "." in first_component or ":" in first_component or first_component == "localhost"
    if separator and has_registry:
        return image
    if separator:
        return f"docker.io/{image}"
    return f"docker.io/library/{image}"


def test_compose_and_quadlet_service_contracts_match_independent_fixture() -> None:
    contract = _read_contract()
    compose = _read_compose()
    compose_services = compose["services"]
    assert set(compose_services) == set(contract["services"])

    for service_name, expected in contract["services"].items():
        compose_service = compose_services[service_name]
        unit = _read_unit(QUADLET_DIR / expected["unit"])
        container = unit["Container"]

        assert container["Image"] == [_quadlet_image_for_compose(compose_service["image"])], service_name

        compose_ports = [str(port) for port in compose_service.get("ports", [])]
        expected_compose_ports = expected.get("ports", [])
        assert compose_ports == expected_compose_ports, service_name
        assert container.get("PublishPort", []) == expected.get("quadlet_ports", expected_compose_ports), service_name

        compose_environment = _compose_environment_keys(compose_service.get("environment"))
        expected_environment = set(expected["environment"])
        assert compose_environment == expected_environment, service_name
        quadlet_environment = {item.partition("=")[0] for item in container.get("Environment", [])}
        assert quadlet_environment == expected_environment, service_name
        assert container.get("NetworkAlias") == [service_name], service_name

        compose_mounts = _compose_named_volumes(compose_service)
        expected_mounts = {tuple(mount) for mount in expected["volumes"]}
        assert compose_mounts == expected_mounts, service_name
        quadlet_mounts = _quadlet_named_volumes(unit)
        expected_quadlet_mounts = {
            (contract["volumes"][volume_name]["unit"], target, mode) for volume_name, target, mode in expected_mounts
        }
        assert quadlet_mounts == expected_quadlet_mounts, service_name


def test_quadlet_volume_names_match_compose_project_scoped_names() -> None:
    contract = _read_contract()
    compose = _read_compose()
    compose_volumes = compose["volumes"]

    assert set(compose_volumes) == set(contract["volumes"])
    for volume_name, expected in contract["volumes"].items():
        declared_volume = validate_json_object(compose_volumes[volume_name] or {})
        declared_name = declared_volume.get("name")
        compose_resource_name = declared_name or f"{compose['name']}_{volume_name}"
        assert compose_resource_name == expected["name"], volume_name
        quadlet_volume = _read_unit(QUADLET_DIR / expected["unit"])
        assert quadlet_volume["Volume"]["VolumeName"] == [expected["name"]], volume_name


def test_quadlet_dependency_edges_preserve_compose_conditions() -> None:
    contract = _read_contract()
    compose_services = _read_compose()["services"]
    compose_edges = {
        (service, dependency, details.get("condition", "service_started"))
        for service, definition in compose_services.items()
        for dependency, details in definition.get("depends_on", {}).items()
    }
    expected_edges = {tuple(edge) for edge in contract["dependencies"]}
    assert compose_edges == expected_edges

    for service, dependency, condition in expected_edges:
        service_unit = _read_unit(QUADLET_DIR / contract["services"][service]["unit"])
        dependency_unit = _read_unit(QUADLET_DIR / contract["services"][dependency]["unit"])
        dependency_service_name = contract["services"][dependency]["unit"].removesuffix(".container") + ".service"
        requires = {token for value in service_unit["Unit"].get("Requires", []) for token in value.split()}
        after = {token for value in service_unit["Unit"].get("After", []) for token in value.split()}
        assert dependency_service_name in requires
        assert dependency_service_name in after
        if condition == "service_healthy":
            assert dependency_unit["Container"].get("Notify") == ["healthy"], dependency
        elif condition == "service_completed_successfully":
            assert dependency_unit["Service"].get("Type") == ["oneshot"], dependency
            assert dependency_unit["Service"].get("RemainAfterExit") == ["yes"], dependency

    assert set(contract["healthy_services"]) == {
        service
        for service, expected in contract["services"].items()
        if _read_unit(QUADLET_DIR / expected["unit"])["Container"].get("Notify") == ["healthy"]
    }
    assert set(contract["oneshot_services"]) == {
        service
        for service, expected in contract["services"].items()
        if _read_unit(QUADLET_DIR / expected["unit"])["Service"].get("Type") == ["oneshot"]
    }


def test_quadlet_stack_target_wants_every_compose_service() -> None:
    contract = _read_contract()
    target = _read_unit(QUADLET_DIR / "filomesa-dev.target")["Unit"]
    expected = {
        expected_service["unit"].removesuffix(".container") + ".service"
        for expected_service in contract["services"].values()
    }
    assert {item for values in target.values() for item in values if item.endswith(".service")} == expected

    for expected_service in contract["services"].values():
        unit = _read_unit(QUADLET_DIR / expected_service["unit"])
        assert unit["Container"].get("Network") == ["filomesa-dev-network.network"]
        assert "filomesa-dev.target" in unit["Unit"].get("PartOf", [])


def test_database_bootstrap_guards_its_shell_flag_against_duplicate_appends() -> None:
    source = DATABASE_BOOTSTRAP.read_text(encoding="utf-8")

    assert "database_bootstrapped_export='export FILOMESA_DEV_DATABASE_BOOTSTRAPPED=true'" in source
    assert 'if ! grep -qxF "$database_bootstrapped_export" "$environment_file"; then' in source
    assert 'printf \'\\n%s\\n\' "$database_bootstrapped_export" >>"$environment_file"' in source


def test_quadlet_installer_is_idempotent_and_renders_the_dev_unit(tmp_path: Path) -> None:
    repo_root = REPO_ROOT
    home = tmp_path / "home"

    install(repo_root, home, bind_address="127.0.0.1", desktop_integration="disabled")
    install(repo_root, home, bind_address="127.0.0.1", desktop_integration="disabled")

    quadlet_directory = home / ".config/containers/systemd"
    installed_units = sorted(path for path in quadlet_directory.iterdir() if path.is_symlink())
    expected_symlinks = {
        path.name for suffix in ("*.container", "*.network", "*.volume") for path in QUADLET_DIR.glob(suffix)
    } - {"filomesa-dev-dev.container"}
    assert {path.name for path in installed_units} == expected_symlinks
    assert all(path.resolve().is_file() for path in installed_units)
    generated_dev_unit = quadlet_directory / "filomesa-dev-dev.container"
    assert not generated_dev_unit.is_symlink()
    generated_dev_unit_text = generated_dev_unit.read_text(encoding="utf-8")
    assert generated_dev_unit_text.startswith("# Generated by install_dev_quadlet.py.")
    assert "@DEV_BIND_ADDRESS@" not in generated_dev_unit_text
    assert "PublishPort=127.0.0.1:25070:25070" in generated_dev_unit_text
    assert (home / ".local/share/filomesa-dev/repo").resolve() == repo_root
    assert (home / ".config/systemd/user/filomesa-dev.target").resolve().is_file()


def test_quadlet_installer_binds_web_ports_to_the_requested_address(tmp_path: Path) -> None:
    home = tmp_path / "home"

    install(REPO_ROOT, home, bind_address="100.64.1.2", desktop_integration="disabled")

    unit_text = (home / ".config/containers/systemd/filomesa-dev-dev.container").read_text(encoding="utf-8")
    for port in ("25070", "25071", "25072", "25073"):
        assert f"PublishPort=100.64.1.2:{port}:{port}" in unit_text


def test_quadlet_installer_rejects_a_non_ipv4_bind_address(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="IPv4"):
        install(REPO_ROOT, tmp_path / "home", bind_address="not-an-ip")


def test_quadlet_installer_refuses_to_replace_a_regular_unit_file(tmp_path: Path) -> None:
    home = tmp_path / "home"
    destination = home / ".config/containers/systemd/filomesa-dev-db.container"
    destination.parent.mkdir(parents=True)
    destination.write_text("user-owned unit\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="non-symlink"):
        install(REPO_ROOT, home, bind_address="127.0.0.1")

    assert destination.read_text(encoding="utf-8") == "user-owned unit\n"
