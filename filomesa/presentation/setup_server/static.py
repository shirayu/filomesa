"""Static asset mount for the setup-only server."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from starlette.staticfiles import StaticFiles

SETUP_STATIC_MOUNT_PATH = "/"


def get_default_setup_static_dir() -> Path:
    """Resolve the packaged setup build, with a source-checkout fallback."""
    import filomesa

    package_root = Path(filomesa.__file__).resolve().parent
    package_dist = package_root / "dist" / "setup"
    if package_dist.is_dir():
        return package_dist
    return package_root.parent / "dist" / "setup"


def mount_setup_static_assets(app: FastAPI, static_dir: Path) -> bool:
    """Mount the setup frontend build directory if it exists; return whether mounted."""
    if not static_dir.is_dir():
        return False
    app.mount(SETUP_STATIC_MOUNT_PATH, StaticFiles(directory=static_dir, html=True), name="setup-static")
    return True


__all__ = ["SETUP_STATIC_MOUNT_PATH", "get_default_setup_static_dir", "mount_setup_static_assets"]
