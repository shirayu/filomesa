from pathlib import Path

from filomesa.infrastructure.config.app_config import AppInfo, StaticFilePaths
from filomesa.infrastructure.config.routing_config import APIRoutingConfig
from filomesa.infrastructure.project_info import ProjectInfo
from filomesa.presentation.constants import APIEndpoint, APIPrefix
from filomesa.presentation.file_body_routes import FILE_BODY_PATHS


def create_app_info() -> AppInfo:
    """Create application information from project metadata."""
    project_info = ProjectInfo.load_from_pyproject()
    return AppInfo(
        title=project_info.title,
        description=project_info.description,
        version=project_info.version,
    )


def create_static_file_paths() -> StaticFilePaths:
    """Create static file paths configuration."""
    import filomesa

    package_root = Path(filomesa.__file__).resolve().parent
    dist_dir = package_root / "dist"
    if not dist_dir.exists():
        candidate = package_root.parent / "dist"
        if candidate.exists():
            dist_dir = candidate
    return StaticFilePaths(
        dist_dir=dist_dir,
        index_html=dist_dir / "index.html",
        manifest_json=dist_dir / "manifest.json",
    )


def create_api_routing_config() -> APIRoutingConfig:
    """Create API routing configuration from presentation constants."""
    return APIRoutingConfig(
        auth_prefix=APIPrefix.AUTH,
        api_prefix=APIPrefix.API,
        file_body_paths=FILE_BODY_PATHS,
        favicon_endpoint=APIEndpoint.FAVICON,
        robots_endpoint=APIEndpoint.ROBOTS,
        manifest_endpoint=APIEndpoint.MANIFEST,
        openapi_endpoint=APIEndpoint.OPENAPI,
        docs_endpoint=APIEndpoint.DOCS,
        redoc_endpoint=APIEndpoint.REDOC,
    )
