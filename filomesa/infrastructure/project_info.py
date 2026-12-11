import os
import tomllib
from importlib import metadata
from pathlib import Path

from pydantic import BaseModel

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.app_release_version import AppReleaseVersion


class ProjectInfo(BaseModel):
    """Project information from pyproject.toml."""

    title: str
    description: str
    version: str
    source_revision: str

    @classmethod
    def load_from_pyproject(cls) -> ProjectInfo:
        """Load project information from package metadata or pyproject.toml."""
        source_revision = os.getenv("FILOMESA_BUILD_REVISION", "unknown")

        for dist_name in ("filomesa",):
            try:
                meta = metadata.metadata(dist_name)
                return cls(
                    title=meta.get("Name", "filomesa"),
                    description=meta.get("Summary", "FiloMesa") or "FiloMesa",
                    version=str(AppReleaseVersion.parse(metadata.version(dist_name))),
                    source_revision=source_revision,
                )
            except metadata.PackageNotFoundError:
                continue

        pyproject_path = Path(__file__).parent.parent.parent / "pyproject.toml"
        if pyproject_path.exists():
            with pyproject_path.open("rb") as f:
                data = tomllib.load(f)
            project = data.get("project", {})
            version = project.get("version")
            if version is None:
                raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "pyproject.toml [project].version is required")
            return cls(
                title=project.get("name", "filomesa"),
                description=project.get("description", "FiloMesa") or "FiloMesa",
                version=str(AppReleaseVersion.parse(version)),
                source_revision=source_revision,
            )

        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, f"pyproject.toml not found at {pyproject_path}")
