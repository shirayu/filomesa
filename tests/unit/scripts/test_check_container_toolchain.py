"""Tests for the production container toolchain contract check."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class ContainerToolchainModule(Protocol):
    def run_check(self, mise_lock_path: Path, dockerfile_path: Path) -> list[str]: ...  # pragma: no cover


def _load_module() -> ContainerToolchainModule:
    script_path = (
        Path(__file__).resolve().parents[3] / "scripts" / "lint" / "py" / "repo" / "check_container_toolchain.py"
    )
    spec = importlib.util.spec_from_file_location("check_container_toolchain", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert isinstance(module, ContainerToolchainModule)
    return module


def _write_inputs(tmp_path: Path, *, node_version: str = "24.20.0") -> tuple[Path, Path]:
    mise_lock = tmp_path / "mise.lock"
    mise_lock.write_text(
        "\n".join(
            [
                "[[tools.python]]",
                'version = "3.14.7"',
                "",
                "[[tools.node]]",
                f'version = "{node_version}"',
                "",
                "[[tools.uv]]",
                'version = "0.12.10"',
            ]
        ),
        encoding="utf-8",
    )
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text(
        "\n".join(
            [
                "FROM ghcr.io/astral-sh/uv:0.12.10 AS uv",
                "FROM python:3.14.7-trixie AS python-builder",
                "FROM node:24.20.0-trixie-slim AS frontend-builder",
                "FROM python:3.14.7-slim-trixie",
            ]
        ),
        encoding="utf-8",
    )
    return mise_lock, dockerfile


def test_run_check_accepts_matching_versions(tmp_path: Path) -> None:
    module = _load_module()
    mise_lock, dockerfile = _write_inputs(tmp_path)

    assert module.run_check(mise_lock, dockerfile) == []


def test_run_check_reports_mismatched_version(tmp_path: Path) -> None:
    module = _load_module()
    mise_lock, dockerfile = _write_inputs(tmp_path, node_version="24.21.0")

    issues = module.run_check(mise_lock, dockerfile)

    assert len(issues) == 1
    assert "node" in issues[0]
    assert "24.20.0" in issues[0]
    assert "24.21.0" in issues[0]


def test_run_check_reports_missing_base_image(tmp_path: Path) -> None:
    module = _load_module()
    mise_lock, dockerfile = _write_inputs(tmp_path)
    dockerfile.write_text("FROM python:3.14.7-trixie\n", encoding="utf-8")

    issues = module.run_check(mise_lock, dockerfile)

    assert "production Dockerfile has no node base image" in issues
    assert "production Dockerfile has no uv base image" in issues
