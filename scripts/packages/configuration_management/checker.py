"""Configuration access inventory validation and project-root checks."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

from .models import (
    ADMIN_SETTINGS_UPDATE_PATHS,
    DEFAULT_INVENTORY_PATH,
    PROVIDER_CREATE_PATHS,
    PROVIDER_RESPONSE_PATHS,
    PROVIDER_UPDATE_PATHS,
    WEB_EDITABLE_MODEL_TARGETS,
    ConfigurationAction,
    ConfigurationOwner,
    ConfigurationSurface,
    ManagementAccessEntry,
    ManagementAccessInventory,
    ProviderConfig,
    WebEditableModelTarget,
    expected_setting_owners,
    flatten_model_paths,
)


def _check_path_coverage(
    entries: tuple[ManagementAccessEntry, ...], expected: dict[str, ConfigurationOwner]
) -> list[str]:
    path_counts = Counter(entry.path for entry in entries)
    issues: list[str] = []

    for path, count in sorted(path_counts.items()):
        if count > 1:
            issues.append(f"duplicate inventory path '{path}' ({count} entries)")

    actual_paths = set(path_counts)
    expected_paths = set(expected)
    for path in sorted(actual_paths - expected_paths):
        issues.append(f"unknown inventory path '{path}'")
    for path in sorted(expected_paths - actual_paths):
        issues.append(f"missing inventory path '{path}'")

    return issues


def _check_access_contract(entry: ManagementAccessEntry) -> list[str]:
    issues: list[str] = []
    for access in entry.access:
        if access.surface is not ConfigurationSurface.ADMIN_API:
            continue
        if (
            ConfigurationAction.READ in access.actions
            and entry.owner is ConfigurationOwner.PROVIDER
            and entry.path not in PROVIDER_RESPONSE_PATHS
        ):
            issues.append(f"admin API read access for '{entry.path}' is not present in ProviderResponse")
        if ConfigurationAction.CREATE in access.actions and entry.path not in PROVIDER_CREATE_PATHS:
            issues.append(f"admin API create access for '{entry.path}' is not present in its create request model")
        update_paths = (
            PROVIDER_UPDATE_PATHS if entry.owner is ConfigurationOwner.PROVIDER else ADMIN_SETTINGS_UPDATE_PATHS
        )
        if ConfigurationAction.UPDATE in access.actions and entry.path not in update_paths:
            issues.append(f"admin API update access for '{entry.path}' is not present in its update request model")
    return issues


def check_inventory(inventory: ManagementAccessInventory, expected: dict[str, ConfigurationOwner]) -> list[str]:
    """Compare inventory paths, owners, and declared operations with source models."""
    issues = _check_path_coverage(inventory.settings, expected)
    for entry in inventory.settings:
        expected_owner = expected.get(entry.path)
        if expected_owner is not None and entry.owner is not expected_owner:
            issues.append(
                f"inventory path '{entry.path}' has owner '{entry.owner.value}', expected '{expected_owner.value}'"
            )
        issues.extend(_check_access_contract(entry))
    return issues


def check_web_editable_reachability(
    inventory: ManagementAccessInventory,
    targets: tuple[WebEditableModelTarget, ...] = WEB_EDITABLE_MODEL_TARGETS,
) -> list[str]:
    """Ensure web-editable declarations match the corresponding PUT models."""
    issues: list[str] = []
    for prefix, domain_model, request_model in targets:
        domain_paths = set(flatten_model_paths(domain_model, prefix))
        request_paths = set(flatten_model_paths(request_model, prefix))
        web_editable_paths = {
            entry.path
            for entry in inventory.settings
            if any(
                access.surface is ConfigurationSurface.ADMIN_UI and ConfigurationAction.UPDATE in access.actions
                for access in entry.access
            )
            and (entry.path == prefix or entry.path.startswith(f"{prefix}."))
        }

        for path in sorted(web_editable_paths - request_paths):
            issues.append(f"web-editable inventory path '{path}' is not present in PUT request model for '{prefix}'")
        for path in sorted(request_paths - web_editable_paths):
            issues.append(f"PUT request model path '{path}' is not declared web_editable for '{prefix}'")
        for path in sorted(domain_paths - request_paths):
            issues.append(f"PUT request model for '{prefix}' does not expose the domain path '{path}'")
        for path in sorted(request_paths - domain_paths):
            issues.append(f"PUT request model for '{prefix}' exposes unknown domain path '{path}'")
    provider_paths = set(flatten_model_paths(ProviderConfig, "provider_config[]")) | {"provider_config[].api_key"}
    provider_create_paths = PROVIDER_CREATE_PATHS
    provider_update_paths = PROVIDER_UPDATE_PATHS
    for entry in inventory.settings:
        if not entry.path.startswith("provider_config[]."):
            continue
        admin_ui_actions = {
            action
            for access in entry.access
            if access.surface is ConfigurationSurface.ADMIN_UI
            for action in access.actions
        }
        expected_editable = entry.path in provider_update_paths
        if expected_editable != (ConfigurationAction.UPDATE in admin_ui_actions):
            issues.append(f"provider admin UI edit access for '{entry.path}' does not match Provider CRUD fields")
        if (entry.path in provider_create_paths) != (ConfigurationAction.CREATE in admin_ui_actions):
            issues.append(f"provider admin UI create access for '{entry.path}' does not match Provider CRUD fields")
        if entry.path not in provider_paths:
            issues.append(f"provider inventory path '{entry.path}' is not present in ProviderConfig")
    return issues


def _load_inventory(path: Path) -> tuple[ManagementAccessInventory | None, list[str]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, [f"{path}: file not found"]
    except json.JSONDecodeError as exc:
        return None, [f"{path}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"]
    except OSError as exc:
        return None, [f"{path}: cannot read file: {exc}"]

    try:
        return ManagementAccessInventory.model_validate(payload), []
    except ValidationError as exc:
        return None, [f"{path}: invalid inventory contract: {error}" for error in exc.errors(include_url=False)]


def run_check(project_root: Path = Path(".")) -> list[str]:
    """Return inventory violations for a repository root."""
    inventory_path = project_root / DEFAULT_INVENTORY_PATH
    inventory, issues = _load_inventory(inventory_path)
    if inventory is None:
        return issues
    for entry in inventory.settings:
        for access in entry.access:
            for evidence in access.evidence:
                if not (project_root / evidence.source).is_file():
                    issues.append(
                        f"inventory path '{entry.path}' references missing evidence source '{evidence.source}'"
                    )
    issues.extend(check_inventory(inventory, expected_setting_owners()))
    issues.extend(check_web_editable_reachability(inventory))
    return issues
