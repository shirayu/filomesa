"""Verify that running Quadlet dev containers use the images their unit files pin.

Quadlet does not recreate a running container when the pinned image changes, and a
stop that skips one unit leaves it on its old image. This check compares the image
each running long-lived container was created from against the image the repository
unit file currently resolves to, so a stale container is reported instead of silently
kept.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import cast

_CONTAINER_NAME_PREFIX = "systemd-"
_ONESHOT_TYPE = "Type=oneshot"

PodmanRunner = Callable[[Sequence[str]], str | None]


def container_name_for_unit(unit_name: str) -> str:
    """Return the container name Quadlet assigns to a unit without an explicit ContainerName."""
    return f"{_CONTAINER_NAME_PREFIX}{unit_name}"


def read_pinned_images(quadlet_directory: Path) -> dict[str, str]:
    """Map each long-lived container unit in the repository Quadlet directory to its pinned image reference."""
    pinned: dict[str, str] = {}
    for unit_file in sorted(quadlet_directory.glob("*.container")):
        lines = [line.strip() for line in unit_file.read_text(encoding="utf-8").splitlines()]
        if _ONESHOT_TYPE in lines:
            continue
        images = [line.partition("=")[2] for line in lines if line.startswith("Image=")]
        if len(images) != 1:
            raise RuntimeError(f"Expected exactly one Image= entry in {unit_file}")
        pinned[unit_file.stem] = images[0]
    return pinned


def _run_podman(arguments: Sequence[str]) -> str | None:
    completed = subprocess.run(  # noqa: S603 - fixed podman invocation without a shell
        ["podman", *arguments],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    return completed.stdout if completed.returncode == 0 else None


def _inspected_image_id(run: PodmanRunner, arguments: Sequence[str], key: str) -> str | None:
    """Return the `key` field of the first `podman inspect` entry, or None when it is absent."""
    output = run(arguments)
    if output is None:
        return None
    entries = cast("object", json.loads(output))
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"Unexpected podman inspect output for {' '.join(arguments)}")
    first = cast("object", entries[0])
    if not isinstance(first, dict):
        raise ValueError(f"Unexpected podman inspect output for {' '.join(arguments)}")
    value = cast("dict[str, object]", first).get(key)
    return value if isinstance(value, str) else None


def find_stale_units(pinned: Mapping[str, str], run: PodmanRunner) -> dict[str, str]:
    """Map each unit whose running container differs from its pinned image to the reason."""
    image_ids: dict[str, str | None] = {}
    stale: dict[str, str] = {}
    for unit_name, image_reference in pinned.items():
        running_id = _inspected_image_id(
            run, ["container", "inspect", "--format", "json", container_name_for_unit(unit_name)], "Image"
        )
        if running_id is None:
            continue
        if image_reference not in image_ids:
            image_ids[image_reference] = _inspected_image_id(
                run, ["image", "inspect", "--format", "json", image_reference], "Id"
            )
        expected_id = image_ids[image_reference]
        if expected_id is None:
            stale[unit_name] = "pinned image is not present locally; pull or build it first"
        elif running_id != expected_id:
            stale[unit_name] = "running container was created from a different image"
    return stale


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--quadlet-directory",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "containers" / "dev" / "quadlet",
        help="Repository directory that owns the Quadlet unit files",
    )
    args = parser.parse_args(argv)

    try:
        pinned_images = read_pinned_images(args.quadlet_directory)
        stale = find_stale_units(pinned_images, _run_podman)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        print(f"ERROR: Could not verify FiloMesa dev Quadlet images: {exc}", file=sys.stderr)
        return 2

    for unit_name, detail in stale.items():
        print(
            f"STALE: {unit_name} ({pinned_images[unit_name]}): {detail}. "
            f"Run: systemctl --user restart {unit_name}.service",
            file=sys.stderr,
        )
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
