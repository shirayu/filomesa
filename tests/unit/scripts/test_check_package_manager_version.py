"""Tests for scripts/lint/py/repo/check_package_manager_version.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Protocol, runtime_checkable

import pytest


@runtime_checkable
class PackageManagerModule(Protocol):
    def _load_package_manager(self, package_json_path: Path) -> str: ...  # pragma: no cover

    def _load_mise_lock_pnpm_version(self, mise_lock_path: Path) -> str: ...  # pragma: no cover

    def main(self) -> int: ...  # pragma: no cover


@pytest.fixture(scope="module")
def package_module() -> PackageManagerModule:
    script_path = (
        Path(__file__).resolve().parents[3] / "scripts" / "lint" / "py" / "repo" / "check_package_manager_version.py"
    )
    spec = importlib.util.spec_from_file_location("check_package_manager_version", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert isinstance(module, PackageManagerModule)
    return module


def test_load_package_manager_missing_key(package_module: PackageManagerModule, tmp_path: Path) -> None:
    package_json = tmp_path / "package.json"
    package_json.write_text('{"name": "app"}', encoding="utf-8")

    with pytest.raises(ValueError, match="missing packageManager"):
        package_module._load_package_manager(package_json)


def test_load_package_manager_reads_value(package_module: PackageManagerModule, tmp_path: Path) -> None:
    package_json = tmp_path / "package.json"
    package_json.write_text('{"packageManager": "pnpm@9.0.0"}', encoding="utf-8")

    assert package_module._load_package_manager(package_json) == "pnpm@9.0.0"


def test_load_mise_lock_pnpm_version_missing_key(package_module: PackageManagerModule, tmp_path: Path) -> None:
    mise_lock = tmp_path / "mise.lock"
    mise_lock.write_text('[tools]\n[tools.node]\nversion = "20.0.0"\n', encoding="utf-8")

    with pytest.raises(ValueError, match="missing tools.pnpm"):
        package_module._load_mise_lock_pnpm_version(mise_lock)


def test_load_mise_lock_pnpm_version_reads_value(package_module: PackageManagerModule, tmp_path: Path) -> None:
    mise_lock = tmp_path / "mise.lock"
    mise_lock.write_text(
        '[[tools.pnpm]]\nversion = "9.1.0"\nbackend = "aqua:pnpm/pnpm"\n',
        encoding="utf-8",
    )

    assert package_module._load_mise_lock_pnpm_version(mise_lock) == "9.1.0"


def test_main_reports_mismatch(
    package_module: PackageManagerModule,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fake_load_package_manager(_path: Path) -> str:
        return "pnpm@9.0.0"

    def fake_load_mise_lock_pnpm_version(_path: Path) -> str:
        return "9.2.0"

    monkeypatch.setattr(package_module, "_load_package_manager", fake_load_package_manager)
    monkeypatch.setattr(package_module, "_load_mise_lock_pnpm_version", fake_load_mise_lock_pnpm_version)

    result = package_module.main()
    captured = capsys.readouterr()

    assert result == 1
    assert "packageManager mismatch" in captured.err
    assert "Expected 'pnpm@9.2.0'" in captured.err


def test_main_success(package_module: PackageManagerModule, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_load_package_manager(_path: Path) -> str:
        return "pnpm@9.1.0"

    def fake_load_mise_lock_pnpm_version(_path: Path) -> str:
        return "9.1.0"

    monkeypatch.setattr(package_module, "_load_package_manager", fake_load_package_manager)
    monkeypatch.setattr(package_module, "_load_mise_lock_pnpm_version", fake_load_mise_lock_pnpm_version)

    assert package_module.main() == 0
