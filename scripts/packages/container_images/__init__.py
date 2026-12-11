"""Shared contracts for container image references."""

from pathlib import Path
from typing import Any, cast

import yaml

IMAGE_SOURCES: dict[str, tuple[Path, ...]] = {
    "postgres": (
        Path("containers/dev/compose.yaml"),
        Path("containers/prod/compose.yaml"),
        Path(".github/workflows/ci.yml"),
        Path("containers/dev/quadlet/filomesa-dev-db.container"),
    ),
    "chrislusf/seaweedfs": (
        Path("containers/dev/compose.yaml"),
        Path("containers/prod/compose.yaml"),
        Path("containers/dev/quadlet/filomesa-dev-seaweedfs-master.container"),
        Path("containers/dev/quadlet/filomesa-dev-seaweedfs-volume.container"),
        Path("containers/dev/quadlet/filomesa-dev-seaweedfs-filer.container"),
        Path("containers/dev/quadlet/filomesa-dev-seaweedfs-s3.container"),
    ),
}

LOCAL_APP_IMAGE_EXPECTATIONS: dict[Path, frozenset[str]] = {
    Path("containers/dev/compose.yaml"): frozenset(
        {
            "localhost/filomesa-dev-runtime:latest",
            "localhost/filomesa-dev:latest",
        }
    ),
    Path("containers/dev/quadlet/filomesa-dev-db-bootstrap.container"): frozenset(
        {"localhost/filomesa-dev-runtime:latest"}
    ),
    Path("containers/dev/quadlet/filomesa-dev-runtime-epoch-recovery.container"): frozenset(
        {"localhost/filomesa-dev-runtime:latest"}
    ),
    Path("containers/dev/quadlet/filomesa-dev-seaweedfs-s3-init.container"): frozenset(
        {"localhost/filomesa-dev-runtime:latest"}
    ),
    Path("containers/dev/quadlet/filomesa-dev-secret-bootstrap.container"): frozenset(
        {"localhost/filomesa-dev-runtime:latest"}
    ),
    Path("containers/dev/quadlet/filomesa-dev-dev.container"): frozenset({"localhost/filomesa-dev:latest"}),
    Path("containers/prod/compose.yaml"): frozenset({"localhost/filomesa-prod:latest"}),
}


def _collect_images(value: object, repository: str, images: set[str]) -> None:
    if isinstance(value, dict):
        for key, child in cast(dict[object, object], value).items():
            if key == "image" and isinstance(child, str) and child.startswith(f"{repository}:"):
                images.add(child)
            _collect_images(child, repository, images)
    elif isinstance(value, list):
        for child in cast(list[object], value):
            _collect_images(child, repository, images)


def _collect_local_app_images(value: object, images: set[str]) -> None:
    if isinstance(value, dict):
        for key, child in cast(dict[object, object], value).items():
            if key == "image" and isinstance(child, str) and child.startswith("localhost/filomesa"):
                images.add(child)
            _collect_local_app_images(child, images)
    elif isinstance(value, list):
        for child in cast(list[object], value):
            _collect_local_app_images(child, images)


def load_images(path: Path, repository: str) -> set[str]:
    """Load references to one image repository from supported container sources."""
    if path.suffix == ".container":
        return _load_quadlet_images(path, repository)

    data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    images: set[str] = set()
    _collect_images(data, repository, images)
    return images


def load_local_app_images(path: Path) -> set[str]:
    """Load locally built FiloMesa application image references from a source."""
    if path.suffix == ".container":
        images: set[str] = set()
        for line in path.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition("=")
            if separator and key == "Image" and value.startswith("localhost/filomesa"):
                images.add(value)
        return images

    data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    images: set[str] = set()
    _collect_local_app_images(data, images)
    return images


def _load_quadlet_images(path: Path, repository: str) -> set[str]:
    images: set[str] = set()
    prefixes = (f"{repository}:", f"docker.io/{repository}:", f"docker.io/library/{repository}:")
    for line in path.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition("=")
        if separator and key == "Image" and value.startswith(prefixes):
            images.add(f"{repository}:{value.rpartition(':')[2]}")
    return images
