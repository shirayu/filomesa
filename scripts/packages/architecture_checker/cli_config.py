"""Configuration loading utilities for CLI."""

import json
import logging
import sys
from pathlib import Path

from scripts.packages.architecture_checker.models.config import AggregateConfig, RaiseCheckerConfig


def load_aggregate_config(config_path: Path, logger: logging.Logger) -> AggregateConfig | None:
    """Load aggregate configuration from JSON file."""
    logger.debug(f"Aggregate config: {config_path}")

    if not config_path.exists():
        logger.error(f"Aggregate config file does not exist: {config_path}")
        sys.exit(1)

    try:
        with open(config_path, encoding="utf-8") as f:
            config_data = json.load(f)
        aggregate_config = AggregateConfig(**config_data)
        logger.info(f"Loaded aggregate configuration from {config_path}")
        return aggregate_config
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse aggregate config JSON: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Failed to load aggregate configuration: {e}")
        sys.exit(1)


def load_raise_config(config_path: Path | None, logger: logging.Logger) -> RaiseCheckerConfig | None:
    """Load raise checker configuration from JSON file."""
    if not config_path:
        return None

    logger.debug(f"Raise config: {config_path}")

    if not config_path.exists():
        logger.error(f"Raise config file does not exist: {config_path}")
        sys.exit(1)

    try:
        with open(config_path, encoding="utf-8") as f:
            raise_config_data = json.load(f)
        raise_checker_config = RaiseCheckerConfig(**raise_config_data)
        logger.info(f"Loaded raise checker configuration from {config_path}")
        return raise_checker_config
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse raise config JSON: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Failed to load raise configuration: {e}")
        sys.exit(1)


def validate_backend_directory(backend_path: Path, logger: logging.Logger) -> None:
    """Validate that backend directory exists and is valid."""
    if not backend_path.exists():
        logger.error(f"Backend directory does not exist: {backend_path}")
        sys.exit(1)

    if not backend_path.is_dir():
        logger.error(f"Backend path is not a directory: {backend_path}")
        sys.exit(1)
