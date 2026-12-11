"""Tests for infrastructure/project_info.py module."""

import os
from importlib import metadata
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.project_info import ProjectInfo


class TestProjectInfo:
    """Test ProjectInfo class."""

    def test_basic_model_creation(self) -> None:
        """Test basic ProjectInfo model creation."""
        info = ProjectInfo(title="test-app", description="Test Description", version="1.2.3", source_revision="abc123")
        assert info.title == "test-app"
        assert info.description == "Test Description"
        assert info.version == "1.2.3"

    @patch.dict(os.environ, {}, clear=True)
    @patch("filomesa.infrastructure.project_info.metadata.metadata")
    def test_load_from_metadata_filomesa(self, mock_metadata: MagicMock) -> None:
        """Test loading from package metadata with 'filomesa' distribution name."""
        mock_meta = {
            "Name": "filomesa",
            "Summary": "FiloMesa Service",
        }
        mock_metadata.return_value = mock_meta

        with patch(
            "filomesa.infrastructure.project_info.metadata.version",
            return_value="2026.10.23.1",
        ):
            info = ProjectInfo.load_from_pyproject()

        assert info.title == "filomesa"
        assert info.description == "FiloMesa Service"
        assert info.version == "2026.10.23.1"

    @patch.dict(
        os.environ,
        {
            "FILOMESA_TITLE": "Custom Title",
            "FILOMESA_DESCRIPTION": "Custom Description",
            "FILOMESA_VERSION": "9.9.9",
            "FILOMESA_BUILD_REVISION": "a" * 40,
        },
        clear=True,
    )
    @patch("filomesa.infrastructure.project_info.metadata.metadata")
    def test_metadata_environment_variables_do_not_override_distribution(self, mock_metadata: MagicMock) -> None:
        """Metadata environment values cannot split package identity across consumers."""
        mock_metadata.return_value = {"Name": "filomesa", "Summary": "FiloMesa"}
        with patch("filomesa.infrastructure.project_info.metadata.version", return_value="2026.10.23.1"):
            info = ProjectInfo.load_from_pyproject()

        assert info.title == "filomesa"
        assert info.description == "FiloMesa"
        assert info.version == "2026.10.23.1"
        assert info.source_revision == "a" * 40

    @patch.dict(os.environ, {"FILOMESA_BUILD_REVISION": "f" * 40}, clear=True)
    @patch("filomesa.infrastructure.project_info.metadata.metadata")
    def test_pyproject_fallback_keeps_explicit_build_revision(self, mock_metadata: MagicMock) -> None:
        """Source checkout metadata fallback retains the build-supplied revision."""
        mock_metadata.side_effect = metadata.PackageNotFoundError
        info = ProjectInfo.load_from_pyproject()

        # The released version changes every release; only the revision is the contract here.
        assert info.version
        assert info.source_revision == "f" * 40

    @patch.dict(os.environ, {}, clear=True)
    @patch("filomesa.infrastructure.project_info.metadata.metadata")
    def test_revision_is_explicitly_unknown_without_build_metadata(self, mock_metadata: MagicMock) -> None:
        """Builds without source metadata do not claim an unrelated commit."""
        mock_metadata.side_effect = metadata.PackageNotFoundError
        info = ProjectInfo.load_from_pyproject()
        assert info.source_revision == "unknown"

    @patch.dict(os.environ, {}, clear=True)
    @patch("filomesa.infrastructure.project_info.metadata.metadata")
    def test_load_from_pyproject_toml(self, mock_metadata: MagicMock) -> None:
        """Test loading from pyproject.toml when metadata is not available."""
        # Metadata not found
        mock_metadata.side_effect = metadata.PackageNotFoundError

        # Use the actual pyproject.toml in the repository
        # This tests the actual code path
        info = ProjectInfo.load_from_pyproject()

        # The actual pyproject.toml should have these values.
        assert info.title == "filomesa"
        assert len(info.description) > 0
        assert len(info.version) > 0

    @patch.dict(os.environ, {}, clear=True)
    @patch("filomesa.infrastructure.project_info.metadata.metadata")
    def test_missing_pyproject_fails_instead_of_returning_fallback(
        self, mock_metadata: MagicMock, tmp_path: Path
    ) -> None:
        """Missing version sources do not become a plausible application version."""
        mock_metadata.side_effect = metadata.PackageNotFoundError
        source_path = tmp_path / "one" / "two" / "module.py"
        with patch("filomesa.infrastructure.project_info.Path", return_value=source_path):
            with pytest.raises(AppException):
                ProjectInfo.load_from_pyproject()

    @patch.dict(os.environ, {}, clear=True)
    @patch("filomesa.infrastructure.project_info.metadata.metadata")
    @pytest.mark.parametrize(
        "project_data",
        [
            {"name": "filomesa", "description": "FiloMesa"},
            {"name": "filomesa", "description": "FiloMesa", "version": "1.0.0"},
            {"name": "filomesa", "description": "FiloMesa", "version": "2026.2.29.1"},
            {"name": "filomesa", "description": "FiloMesa", "version": "2026.10.23.0"},
        ],
    )
    def test_missing_or_invalid_pyproject_version_fails(
        self, mock_metadata: MagicMock, tmp_path: Path, project_data: dict[str, str]
    ) -> None:
        mock_metadata.side_effect = metadata.PackageNotFoundError
        pyproject_path = tmp_path / "pyproject.toml"
        project_fields = "\n".join(f'{key} = "{value}"' for key, value in project_data.items())
        pyproject_path.write_text(f"[project]\n{project_fields}\n")

        source_path = tmp_path / "one" / "two" / "module.py"
        with patch("filomesa.infrastructure.project_info.Path", return_value=source_path):
            with pytest.raises(AppException):
                ProjectInfo.load_from_pyproject()

    @patch.dict(os.environ, {}, clear=True)
    @patch("filomesa.infrastructure.project_info.metadata.metadata")
    def test_invalid_distribution_version_fails(self, mock_metadata: MagicMock) -> None:
        mock_metadata.return_value = {"Name": "filomesa", "Summary": "FiloMesa"}
        with patch("filomesa.infrastructure.project_info.metadata.version", return_value="1.0.0"):
            with pytest.raises(AppException):
                ProjectInfo.load_from_pyproject()

    @patch.dict(os.environ, {}, clear=True)
    @patch("filomesa.infrastructure.project_info.metadata.metadata")
    def test_load_metadata_with_empty_summary(self, mock_metadata: MagicMock) -> None:
        """Test loading metadata with empty Summary field."""
        mock_meta = {
            "Name": "test-app",
            "Summary": "",
        }
        mock_metadata.return_value = mock_meta

        with patch(
            "filomesa.infrastructure.project_info.metadata.version",
            return_value="2026.10.23.1",
        ):
            info = ProjectInfo.load_from_pyproject()

        assert info.title == "test-app"
        assert info.description == "FiloMesa"  # Falls back to default
        assert info.version == "2026.10.23.1"

    @patch.dict(os.environ, {}, clear=True)
    @patch("filomesa.infrastructure.project_info.metadata.metadata")
    def test_load_from_pyproject_toml_with_empty_description(self, mock_metadata: MagicMock) -> None:
        """Test empty description fallback in metadata."""
        mock_meta = {
            "Name": "test-app",
            "Summary": None,  # None description
        }
        mock_metadata.return_value = mock_meta

        with patch(
            "filomesa.infrastructure.project_info.metadata.version",
            return_value="2026.10.23.1",
        ):
            info = ProjectInfo.load_from_pyproject()

        assert info.title == "test-app"
        assert info.description == "FiloMesa"  # Falls back to default
        assert info.version == "2026.10.23.1"

    @patch.dict(os.environ, {}, clear=True)
    @patch("filomesa.infrastructure.project_info.metadata.metadata")
    def test_load_from_pyproject_toml_missing_name(self, mock_metadata: MagicMock) -> None:
        """Test metadata with missing Name field."""
        mock_meta: dict[str, str] = {}  # Empty metadata
        mock_metadata.return_value = mock_meta

        with patch(
            "filomesa.infrastructure.project_info.metadata.version",
            return_value="2026.10.23.1",
        ):
            info = ProjectInfo.load_from_pyproject()

        assert info.title == "filomesa"  # Falls back to default
        assert info.description == "FiloMesa"
        assert info.version == "2026.10.23.1"
