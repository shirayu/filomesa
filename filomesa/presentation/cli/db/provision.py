"""Fresh database provisioning command."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
from pathlib import Path
from typing import Any

from pydantic import SecretStr, ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import SystemConfigDefaults
from filomesa.infrastructure.config.deployment_config_file import read_owner_only_value
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand
from filomesa.presentation.cli.db.llm_provider_prompt import resolve_llm_provider_urls
from filomesa.presentation.constants import EnvVar

logger = logging.getLogger(__name__)


def _resolve_database_url(args: argparse.Namespace) -> str | None:
    """Resolve a provisioning URL from one explicitly selected source."""
    raw_database_url: object = getattr(args, "database_url", None)
    database_url = raw_database_url if isinstance(raw_database_url, str) else None
    raw_database_url_file: object = getattr(args, "database_url_file", None)
    database_url_file = raw_database_url_file if isinstance(raw_database_url_file, Path) else None
    if database_url is not None and database_url_file is not None:
        rich_console.print_error(
            "Provide the database URL either as an argument or through --database-url-file, not both.",
            title="Configuration Error",
        )
        return None
    if database_url_file is not None:
        try:
            return read_owner_only_value(database_url_file, label="Database URL file")
        except AppException as exc:
            rich_console.print_error(
                exc.message or "Could not read the database URL file.", title="Configuration Error"
            )
            return None
    if database_url is None:
        rich_console.print_error("A database URL or --database-url-file is required.", title="Configuration Error")
    return database_url


def _resolve_epoch_secret(args: argparse.Namespace) -> str | None:
    """Resolve the runtime-write epoch token from a file or environment."""
    raw_epoch_file: object = getattr(args, "epoch_token_file", None)
    epoch_file = raw_epoch_file if isinstance(raw_epoch_file, Path) else None
    try:
        epoch_secret = (
            read_owner_only_value(epoch_file, label="Runtime-write epoch token file")
            if epoch_file is not None
            else os.environ.get(EnvVar.RUNTIME_WRITE_EPOCH_TOKEN.value)
        )
    except AppException as exc:
        rich_console.print_error(
            exc.message or "Could not read the runtime-write epoch token file.",
            title="Configuration Error",
        )
        return None
    if not epoch_secret:
        rich_console.print_error(
            f"{EnvVar.RUNTIME_WRITE_EPOCH_TOKEN.value} is required for database provisioning.",
            title="Configuration Error",
        )
        return None
    return epoch_secret


async def _verify_existing_database(manager: Any) -> bool:
    """Verify a current database without applying migration or repair."""
    from filomesa.infrastructure.database.migrations import format_migration_head_failure

    migration = await manager.check_migration_head()
    drift = await manager.check_schema()
    installation = await manager.check_installation_state()

    failures: list[str] = []
    if not migration.is_current:
        failures.append(format_migration_head_failure(migration))
    if drift.has_drift:
        drift.log_all()
        failures.append(f"Database schema differs from the current schema. {drift.remediation_message()}")
    if installation is None:
        failures.append(
            "Database installation state is missing. A retained database needs an explicitly reviewed "
            "migration or cutover procedure before startup."
        )
    if failures:
        rich_console.print_error(
            "\n\n".join(failures) + "\n\nNo migration or repair was applied.",
            title="Database Verification Failed",
        )
        return False
    rich_console.print_success(
        "Existing current database verified without migration or repair.",
        title="Database Verified",
    )
    return True


async def _provision_or_verify(manager: Any, args: argparse.Namespace) -> bool:
    """Run the explicitly selected fresh, verify-only, or initialize-if-empty path."""
    if getattr(args, "verify_existing", False):
        return await _verify_existing_database(manager)

    if getattr(args, "initialize_if_empty", False):
        try:
            database_is_empty = await manager.is_database_empty()
        except Exception:
            logger.exception("Could not inspect database emptiness before initialization")
            rich_console.print_error(
                "Could not inspect whether the database is empty. Confirm the database is reachable and retry.",
                title="Database Initialization Check Failed",
            )
            return False
        if not database_is_empty:
            return await _verify_existing_database(manager)

    with rich_console.status("Provisioning database..."):
        initialized = await manager.initialize_database()
    if initialized is None:
        return False
    rich_console.print_success(
        "Database provisioned. Installation remains pending until setup completes.",
        title="Database Provisioned",
    )
    return True


class ProvisionCommand(BaseCommand):
    """Provision the current database without creating an administrator."""

    name = "provision"
    help = "Provision a fresh database and leave installation setup pending"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add provisioning arguments."""
        parser.add_argument(
            "database_url",
            nargs="?",
            help="Database URL (e.g. postgresql+asyncpg://user:pass@localhost:5432/dbname)",
        )
        parser.add_argument(
            "--database-url-file",
            type=Path,
            help="Owner-only file containing the database URL",
        )
        parser.add_argument(
            "--runtime-write-epoch-token-file",
            dest="epoch_token_file",
            type=Path,
            help="Owner-only file containing the active runtime-write epoch token",
        )
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument(
            "--verify-existing",
            action="store_true",
            help="Verify an existing database without initializing, migrating, or repairing it",
        )
        mode.add_argument(
            "--initialize-if-empty",
            action="store_true",
            help="Initialize an empty database or verify an existing current database without mutation",
        )
        parser.add_argument(
            "--non-interactive",
            action="store_true",
            help="Use the default provider URLs without prompting",
        )
        parser.add_argument(
            "--llm-provider-base-url",
            default=None,
            help="LLM provider base URL (leave empty to use the default shown in the prompt)",
        )
        parser.add_argument(
            "--llm-provider-model-management-url",
            default=None,
            help="LLM provider model management URL (leave empty to use the default shown in the prompt)",
        )

    def handle(self, args: argparse.Namespace) -> bool:
        """Create current metadata, artifacts, active epoch, and PENDING state."""
        from filomesa.infrastructure.database.provisioning import create_database_provisioning_manager

        database_url = _resolve_database_url(args)
        if database_url is None:
            return False

        epoch_secret = _resolve_epoch_secret(args)
        if epoch_secret is None:
            return False

        try:
            from filomesa.infrastructure.database.runtime_write_contract import runtime_write_epoch_from_token

            runtime_write_epoch_from_token(
                token=SecretStr(epoch_secret),
                release_identity="db-provision",
                release_generation=1,
            )
        except ValidationError, ValueError:
            rich_console.print_error(
                "The runtime-write epoch token is invalid; provide an ASCII token with at least 43 characters.",
                title="Configuration Error",
            )
            return False

        base_url, model_management_url = resolve_llm_provider_urls(args)
        from filomesa.domain.value_objects.system_config import LLMProviderSettings, SystemConfig

        system_config = SystemConfig(
            llm_provider=LLMProviderSettings(
                provider_type=SystemConfigDefaults.LLM_PROVIDER_TYPE,
                base_url=base_url,
                api_key=None,
                timeout_seconds=SystemConfigDefaults.LLM_PROVIDER_TIMEOUT,
                model_management_url=model_management_url,
            )
        )
        from filomesa.presentation.app_factory import create_schema_settings

        temp_settings = create_schema_settings(database_url, system_config, SecretStr(epoch_secret))
        from filomesa.infrastructure.database.connection import DatabaseManager

        db_manager = DatabaseManager(database_url)
        manager = create_database_provisioning_manager(db_manager, temp_settings)

        async def _provision() -> bool:
            try:
                return await _provision_or_verify(manager, args)
            finally:
                await db_manager.close()

        return asyncio.run(_provision())


__all__ = ["ProvisionCommand"]
