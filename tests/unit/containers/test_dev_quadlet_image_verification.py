"""Regression checks for the running-image verification of the Quadlet development stack."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import pytest
import yaml

from scripts.tools.verify_dev_quadlet_images import find_stale_units, main, read_pinned_images
from tests.factories import validate_json_object

REPO_ROOT = Path(__file__).resolve().parents[3]
QUADLET_DIR = REPO_ROOT / "containers/dev/quadlet"
COMPOSE_FILE = REPO_ROOT / "containers/dev/compose.yaml"

OLD_ID = "a" * 64
NEW_ID = "b" * 64
SEAWEED_IMAGE = "docker.io/chrislusf/seaweedfs:4.57"
MASTER_UNIT = "filomesa-dev-seaweedfs-master"
FILER_UNIT = "filomesa-dev-seaweedfs-filer"
MASTER_CONTAINER = "systemd-filomesa-dev-seaweedfs-master"
FILER_CONTAINER = "systemd-filomesa-dev-seaweedfs-filer"
PINNED = {MASTER_UNIT: SEAWEED_IMAGE, FILER_UNIT: SEAWEED_IMAGE}


class _FakePodman:
    """Answers `podman inspect` calls from fixed container and image tables."""

    def __init__(self, containers: dict[str, str], images: dict[str, str]) -> None:
        self._containers = containers
        self._images = images

    def __call__(self, arguments: Sequence[str]) -> str | None:
        kind, target = arguments[0], arguments[-1]
        if kind == "container":
            image_id = self._containers.get(target)
            return None if image_id is None else json.dumps([{"Image": image_id, "Name": target}])
        image_id = self._images.get(target)
        return None if image_id is None else json.dumps([{"Id": image_id}])


def test_pinned_images_follow_repository_units_and_skip_oneshot_units() -> None:
    pinned = read_pinned_images(QUADLET_DIR)

    compose = validate_json_object(yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8")))
    compose_master_image = compose["services"]["seaweedfs-master"]["image"]
    assert pinned[MASTER_UNIT] == f"docker.io/{compose_master_image}"
    assert "filomesa-dev-db-bootstrap" not in pinned
    assert "filomesa-dev-seaweedfs-s3-init" not in pinned
    assert "filomesa-dev-dev" in pinned


def test_a_container_on_an_older_image_than_its_pinned_tag_is_reported() -> None:
    podman = _FakePodman(
        containers={MASTER_CONTAINER: OLD_ID, FILER_CONTAINER: NEW_ID},
        images={SEAWEED_IMAGE: NEW_ID},
    )

    assert list(find_stale_units(PINNED, podman)) == [MASTER_UNIT]


def test_matching_and_not_running_containers_are_not_reported() -> None:
    podman = _FakePodman(containers={FILER_CONTAINER: NEW_ID}, images={SEAWEED_IMAGE: NEW_ID})

    assert find_stale_units(PINNED, podman) == {}


def test_a_running_container_whose_pinned_image_is_missing_locally_is_reported() -> None:
    podman = _FakePodman(containers={MASTER_CONTAINER: OLD_ID}, images={})

    stale = find_stale_units({MASTER_UNIT: SEAWEED_IMAGE}, podman)

    assert list(stale) == [MASTER_UNIT]
    assert "not present locally" in stale[MASTER_UNIT]


def test_entrypoint_exits_nonzero_and_names_the_restart_command_for_a_stale_unit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    unit_directory = tmp_path / "quadlet"
    unit_directory.mkdir()
    (unit_directory / f"{MASTER_UNIT}.container").write_text(f"[Container]\nImage={SEAWEED_IMAGE}\n", encoding="utf-8")
    monkeypatch.setattr(
        "scripts.tools.verify_dev_quadlet_images._run_podman",
        _FakePodman({MASTER_CONTAINER: OLD_ID}, {SEAWEED_IMAGE: NEW_ID}),
    )

    assert main(["--quadlet-directory", str(unit_directory)]) == 1
    assert f"systemctl --user restart {MASTER_UNIT}.service" in capsys.readouterr().err
