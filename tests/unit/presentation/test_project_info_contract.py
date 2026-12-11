"""Tests that user-facing application versions share distribution metadata."""

import tomllib
from pathlib import Path

import pytest

from filomesa.domain.services.release_source import StableRelease
from filomesa.infrastructure.project_info import ProjectInfo
from filomesa.presentation.api.admin.version_info import get_version_info
from filomesa.presentation.app_factory import create_schema_app, create_schema_settings
from filomesa.presentation.cli.main import CLI
from filomesa.presentation.config_factory import create_app_info
from filomesa.usecase.release_update import CheckReleaseUpdateUseCase


class _NoReleaseSource:
    async def get_latest_stable_release(self) -> StableRelease | None:
        return None


def test_metadata_overrides_do_not_change_cli_or_openapi_version(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("FILOMESA_TITLE", "custom title")
    monkeypatch.setenv("FILOMESA_DESCRIPTION", "custom description")
    monkeypatch.setenv("FILOMESA_VERSION", "9.9.9")
    monkeypatch.delenv("FILOMESA_BUILD_REVISION", raising=False)

    project_info = ProjectInfo.load_from_pyproject()
    expected_version = tomllib.loads(Path("pyproject.toml").read_text())["project"]["version"]
    assert project_info.version == expected_version
    app_info = create_app_info()
    assert app_info.version == project_info.version

    parser = CLI().create_parser()
    with pytest.raises(SystemExit) as exit_info:
        parser.parse_args(["--version"])
    assert exit_info.value.code == 0
    assert f"filomesa {project_info.version}" in capsys.readouterr().out

    app = create_schema_app(settings=create_schema_settings("postgresql+asyncpg://user:password@localhost/test"))
    assert app.version == project_info.version
    assert app.openapi()["info"]["version"] == project_info.version


@pytest.mark.asyncio
async def test_version_info_uses_distribution_metadata_despite_legacy_environment_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FILOMESA_TITLE", "custom title")
    monkeypatch.setenv("FILOMESA_DESCRIPTION", "custom description")
    monkeypatch.setenv("FILOMESA_VERSION", "9.9.9")

    project_info = ProjectInfo.load_from_pyproject()
    response = await get_version_info(CheckReleaseUpdateUseCase(_NoReleaseSource()))

    expected_version = tomllib.loads(Path("pyproject.toml").read_text())["project"]["version"]
    assert project_info.version == expected_version
    assert response.build.application_version == project_info.version
    assert response.build.source_revision == project_info.source_revision
