"""Shared fixtures for architecture_checker formatter tests."""

from pathlib import Path

import pytest

from scripts.packages.architecture_checker.models.config import ArchitectureConfig
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.statistics import DependencyCount, LayerStatistics


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """Create temporary project root."""
    return tmp_path


@pytest.fixture
def config(project_root: Path) -> ArchitectureConfig:
    """Create test architecture configuration."""
    backend_root = project_root / "backend"
    backend_root.mkdir(parents=True, exist_ok=True)

    config = ArchitectureConfig.create_clean_architecture(backend_root=backend_root, package_name="test_app")

    # Create layer directories
    for layer_config in config.layers.values():
        layer_config.path.mkdir(parents=True, exist_ok=True)

    return config


@pytest.fixture
def layer_stats() -> dict[LayerType, LayerStatistics]:
    """Create test layer statistics."""
    return {
        LayerType.DOMAIN: LayerStatistics(
            files=5,
            lines_of_code=200,
            violations=0,
            dependencies=DependencyCount(
                domain=10,
                usecase=0,
                infrastructure=0,
                presentation=0,
                external=5,
                standard_library=15,
            ),
        ),
        LayerType.USECASE: LayerStatistics(
            files=8,
            lines_of_code=350,
            violations=1,
            dependencies=DependencyCount(
                domain=20,
                usecase=5,
                infrastructure=1,
                presentation=0,
                external=10,
                standard_library=20,
            ),
        ),
        LayerType.INFRASTRUCTURE: LayerStatistics(
            files=12,
            lines_of_code=500,
            violations=0,
            dependencies=DependencyCount(
                domain=30,
                usecase=0,
                infrastructure=15,
                presentation=0,
                external=25,
                standard_library=30,
            ),
        ),
        LayerType.PRESENTATION: LayerStatistics(
            files=10,
            lines_of_code=400,
            violations=0,
            dependencies=DependencyCount(
                domain=15,
                usecase=20,
                infrastructure=10,
                presentation=5,
                external=15,
                standard_library=25,
            ),
        ),
    }
