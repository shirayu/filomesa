from pathlib import Path

from pydantic import BaseModel


class AppInfo(BaseModel):
    """Application information for FastAPI configuration."""

    title: str
    description: str
    version: str


class StaticFilePaths(BaseModel):
    """Static file paths configuration."""

    dist_dir: Path
    index_html: Path
    manifest_json: Path
