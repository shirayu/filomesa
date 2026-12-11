"""Tests for project information schemas."""

import re

from filomesa.infrastructure.project_info import ProjectInfo


class TestProjectInfo:
    """Test cases for ProjectInfo."""

    def test_valid_project_info(self) -> None:
        """Test valid project info creation."""
        project_info = ProjectInfo(
            title="test-app",
            description="Test Application",
            version="2026.1.1.1",
            source_revision="unknown",
        )

        assert project_info.title == "test-app"
        assert project_info.description == "Test Application"
        assert project_info.version == "2026.1.1.1"

    def test_load_from_pyproject_actual_file(self) -> None:
        """Test loading from actual pyproject.toml file."""
        project_info = ProjectInfo.load_from_pyproject()

        # Validate that strings have content
        assert len(project_info.title) > 0
        assert len(project_info.description) > 0
        assert len(project_info.version) > 0

        # Validate expected values from actual pyproject.toml
        assert project_info.title == "filomesa"
        assert project_info.description == "FiloMesa"
        # The version changes every release; assert only the CalVer shape (YYYY.M.D.N).
        assert re.fullmatch(r"\d{4}\.\d{1,2}\.\d{1,2}\.\d+", project_info.version)
