from __future__ import annotations

from pathlib import Path

import pytest

from scripts.tools.sync_toolchain_references import (
    sync_container_toolchain,
    sync_package_manager,
)


def _write_mise_lock(tmp_path: Path) -> Path:
    mise_lock = tmp_path / "mise.lock"
    mise_lock.write_text(
        "\n".join(
            [
                "[[tools.pnpm]]",
                'version = "12.8.1"',
                "",
                "[[tools.python]]",
                'version = "3.14.8"',
                "",
                "[[tools.node]]",
                'version = "24.22.0"',
                "",
                "[[tools.uv]]",
                'version = "0.12.21"',
            ]
        ),
        encoding="utf-8",
    )
    return mise_lock


def test_sync_package_manager_updates_only_the_declared_version(tmp_path: Path) -> None:
    package_json = tmp_path / "package.json"
    original = '{\n  "name": "fixture",\n  "packageManager": "pnpm@12.6.0"\n}\n'
    package_json.write_text(original, encoding="utf-8")

    changed = sync_package_manager(package_json, _write_mise_lock(tmp_path))

    assert changed is True
    assert package_json.read_text(encoding="utf-8") == original.replace('"pnpm@12.6.0"', '"pnpm@12.8.1"')


def test_sync_package_manager_updates_only_the_root_json_field(tmp_path: Path) -> None:
    package_json = tmp_path / "package.json"
    original = (
        '{\n  "name": "fixture",\n  "metadata": {"packageManager": "unchanged"},\n'
        '  "packageManager" :  "pnpm@12.6.0"\n}\n'
    )
    package_json.write_text(original, encoding="utf-8")

    changed = sync_package_manager(package_json, _write_mise_lock(tmp_path))

    assert changed is True
    assert package_json.read_text(encoding="utf-8") == original.replace('"pnpm@12.6.0"', '"pnpm@12.8.1"')


def test_sync_package_manager_is_idempotent(tmp_path: Path) -> None:
    package_json = tmp_path / "package.json"
    package_json.write_text('{"packageManager":"pnpm@12.8.1"}\n', encoding="utf-8")

    assert sync_package_manager(package_json, _write_mise_lock(tmp_path)) is False


def test_sync_package_manager_rejects_missing_field(tmp_path: Path) -> None:
    package_json = tmp_path / "package.json"
    package_json.write_text('{"name":"fixture"}\n', encoding="utf-8")

    with pytest.raises(ValueError, match="missing packageManager"):
        sync_package_manager(package_json, _write_mise_lock(tmp_path))


def test_sync_container_toolchain_updates_base_images_and_preserves_image_suffixes(
    tmp_path: Path,
) -> None:
    mise_lock = _write_mise_lock(tmp_path)
    dockerfile = tmp_path / "Dockerfile"
    original = "\n".join(
        [
            "FROM ghcr.io/astral-sh/uv:0.12.19 AS uv",
            "FROM python:3.14.7-trixie AS python-builder",
            "FROM node:24.21.0-trixie-slim AS frontend-builder",
            "FROM python:3.14.7-slim-trixie",
            "",
        ]
    )
    dockerfile.write_text(original, encoding="utf-8")

    changed = sync_container_toolchain(dockerfile, mise_lock)

    assert changed is True
    assert dockerfile.read_text(encoding="utf-8") == "\n".join(
        [
            "FROM ghcr.io/astral-sh/uv:0.12.21 AS uv",
            "FROM python:3.14.8-trixie AS python-builder",
            "FROM node:24.22.0-trixie-slim AS frontend-builder",
            "FROM python:3.14.8-slim-trixie",
            "",
        ]
    )
    assert sync_container_toolchain(dockerfile, mise_lock) is False


def test_sync_container_toolchain_rejects_missing_image_without_writing(tmp_path: Path) -> None:
    mise_lock = _write_mise_lock(tmp_path)
    dockerfile = tmp_path / "Dockerfile"
    original = "FROM python:3.14.7-trixie\n"
    dockerfile.write_text(original, encoding="utf-8")

    with pytest.raises(ValueError, match="no base image for: node, uv"):
        sync_container_toolchain(dockerfile, mise_lock)

    assert dockerfile.read_text(encoding="utf-8") == original
