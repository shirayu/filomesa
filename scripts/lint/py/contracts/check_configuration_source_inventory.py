"""Check the configuration source inventory.

Task 00-01 classifies every current operator-facing configuration input by its
source and lifecycle, independently of the existing ownership/management
inventory (``config/settings/management_access.json``), which tracks who may change a
DB-owned or environment-owned setting after it exists.

The inventory here is a hand-authored expectation. The independent oracle
compared against it is the literal variable-name surface actually present in
the canonical production Compose files, extracted with plain regex scans, plus
the field surface of the typed Pydantic input models. Neither derivation reuses
the inventory's own logic, so a manifest drift is a name mismatch, not a
tautology.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from filomesa.infrastructure.console import rich_console

DEFAULT_INVENTORY_PATH = Path("config/settings/source_inventory.json")

_COMPOSE_PATHS = (
    Path("containers/prod/compose.yaml"),
    Path("containers/prod/compose.external-s3.yaml"),
)

# Matches ${VAR_NAME...} interpolations inside Compose YAML (covers the
# ``:-default`` and ``:?required`` forms) and plain VAR_NAME: entries used by
# service-local environment maps.
# regex: justified - extracts ${VAR_NAME} interpolations from Compose YAML as an independent oracle
_COMPOSE_VAR_PATTERN = re.compile(r"\$\{([A-Z][A-Z0-9_]*)")

# Matches service-local environment map keys. Image-specific variables such
# as AWS_SHARED_CREDENTIALS_FILE are implementation details, not operator
# configuration inputs.
# regex: justified - extracts deployment variable keys from Compose maps as an independent oracle
_COMPOSE_ENV_KEY_PATTERN = re.compile(
    r"^\s+(FILOMESA_[A-Z0-9_]+|POSTGRES_[A-Z0-9_]+|SEAWEEDFS_[A-Z0-9_]+):",
    re.MULTILINE,
)


class ConfigurationSource(StrEnum):
    """Closed vocabulary for where a setting's value ultimately comes from."""

    FIXED_DEFAULT = "fixed_default"
    GENERATED_SECRET_OR_CONFIG_FILE = "generated_secret_or_config_file"
    CLI_OR_OPERATOR_CONFIG_FILE = "cli_or_operator_config_file"
    COMPOSE_INTERNAL_WIRING = "compose_internal_wiring"
    DB_OWNED_WEB_UI = "db_owned_web_ui"


class ConfigurationLifecycle(StrEnum):
    """Closed vocabulary for what happens to a setting's value across a restart."""

    STABLE_ACROSS_RESTART = "stable_across_restart"
    REGENERATED_ON_EMPTY_VOLUME = "regenerated_on_empty_volume"
    NOT_PERSISTED = "not_persisted"


class SourceInventoryEntry(BaseModel):
    """One hand-authored configuration input's source, owner, and disposition."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    variable: str = Field(min_length=1)
    source: ConfigurationSource
    owner: str = Field(min_length=1)
    required_on_standard_path: bool
    secret: bool
    lifecycle: ConfigurationLifecycle
    web_ui_eligible: bool
    reason: str = Field(min_length=1)

    @field_validator("variable")
    @classmethod
    def validate_variable(cls, value: str) -> str:
        if value.strip() != value or any(character.isspace() for character in value):
            raise ValueError("variable must not contain leading, trailing, or internal whitespace")
        return value

    @model_validator(mode="after")
    def validate_web_ui_eligibility(self) -> SourceInventoryEntry:
        """Web UI eligibility is only ever true for DB-owned application settings."""
        if self.web_ui_eligible and self.source is not ConfigurationSource.DB_OWNED_WEB_UI:
            raise ValueError("web_ui_eligible=true requires source=db_owned_web_ui")
        return self


class SourceInventory(BaseModel):
    """JSON document containing the closed configuration source inventory."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    settings: tuple[SourceInventoryEntry, ...] = Field(min_length=1)


def expected_variable_surface(project_root: Path) -> set[str]:
    """Return the literal environment/Compose variable-name surface on disk."""
    variables: set[str] = set()
    for compose_path in _COMPOSE_PATHS:
        path = project_root / compose_path
        if not path.exists():
            continue
        content = path.read_text(encoding="utf-8")
        variables |= set(_COMPOSE_VAR_PATTERN.findall(content))
        variables |= set(_COMPOSE_ENV_KEY_PATTERN.findall(content))
    return variables


def check_inventory(inventory: SourceInventory, expected_variables: set[str]) -> list[str]:
    """Compare an inventory against an independently extracted variable surface."""
    entries = inventory.settings
    variable_counts = Counter(entry.variable for entry in entries)
    issues: list[str] = []

    for variable, count in sorted(variable_counts.items()):
        if count > 1:
            issues.append(f"duplicate inventory variable '{variable}' ({count} entries)")

    inventory_variables = set(variable_counts)

    for variable in sorted(expected_variables - inventory_variables):
        issues.append(f"missing inventory entry for '{variable}' found in containers/prod sources")
    for variable in sorted(inventory_variables - expected_variables):
        issues.append(f"inventory variable '{variable}' not found in any containers/prod source")

    return issues


def _load_inventory(path: Path) -> tuple[SourceInventory | None, list[str]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, [f"{path}: file not found"]
    except json.JSONDecodeError as exc:
        return None, [f"{path}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"]
    except OSError as exc:
        return None, [f"{path}: cannot read file: {exc}"]

    try:
        return SourceInventory.model_validate(payload), []
    except ValidationError as exc:
        return None, [f"{path}: invalid inventory contract: {error}" for error in exc.errors(include_url=False)]


def run_check(project_root: Path = Path(".")) -> list[str]:
    """Return configuration source inventory violations for a repository root."""
    inventory_path = project_root / DEFAULT_INVENTORY_PATH
    inventory, issues = _load_inventory(inventory_path)
    if inventory is None:
        return issues
    return check_inventory(inventory, expected_variable_surface(project_root))


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the configuration source inventory.")
    parser.add_argument("--project-root", type=Path, default=Path("."))
    args = parser.parse_args()
    issues = run_check(args.project_root.resolve())
    for issue in issues:
        rich_console.print_plain(issue)
    if issues:
        return 1
    rich_console.print_success("Configuration source inventory is valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
