"""Reviewed field inventory for MaintenanceSettings -> MaintenanceSettingsResponse.

This is an independent trip-wire, not a derivation from the response/builder
source: the inventory below is a hand-written fixture. If a future field is
added to ``MaintenanceSettings`` without updating both this inventory and
``build_maintenance_settings_response``, the comparison assertions here fail.
"""

from __future__ import annotations

from typing import get_args, get_origin

import pytest
from pydantic import BaseModel

from filomesa.infrastructure.config.maintenance import MaintenanceSettings
from filomesa.presentation.schemas.responses.maintenance import MaintenanceSettingsResponse

# Every MaintenanceSettings field, flattened to dotted paths, classified as
# "public" (safe to expose read-only) or "excluded" (never surfaced) with a
# reason. All current fields are public: MaintenanceSettings carries no
# secrets (timeouts, worker counts, retention windows, feature toggles only).
REVIEWED_MAINTENANCE_FIELD_INVENTORY: dict[str, str] = {
    "enabled": "public",
    "shutdown_grace_seconds": "public",
    "export_job_heartbeat_interval_seconds": "public",
    "export_job_stale_after_seconds": "public",
    "image_transformer.max_workers": "public",
    "image_transformer.queue_limit": "public",
    "image_transformer.acquire_timeout": "public",
    "image_transformer.transform_timeout": "public",
    "password_hasher.max_workers": "public",
    "password_hasher.queue_limit": "public",
    "password_hasher.acquire_timeout": "public",
    "password_hasher.call_timeout": "public",
    "cleanup_old_sessions.enabled": "public",
    "cleanup_old_sessions.interval_seconds": "public",
    "cleanup_old_sessions.startup_delay_seconds": "public",
    "cleanup_old_sessions.timeout_seconds": "public",
    "cleanup_old_sessions.batch_limit": "public",
    "cleanup_old_sessions.retention_days": "public",
    "cleanup_expired_pending_media.enabled": "public",
    "cleanup_expired_pending_media.interval_seconds": "public",
    "cleanup_expired_pending_media.startup_delay_seconds": "public",
    "cleanup_expired_pending_media.timeout_seconds": "public",
    "cleanup_expired_pending_media.pending_retention_seconds": "public",
    "cleanup_expired_pending_media.page_limit": "public",
    "cleanup_expired_pending_media.expired_pending_warning_threshold": "public",
    "scan_media_integrity.enabled": "public",
    "scan_media_integrity.interval_seconds": "public",
    "scan_media_integrity.startup_delay_seconds": "public",
    "scan_media_integrity.timeout_seconds": "public",
    "scan_media_integrity.scan_max_pages": "public",
    "scan_media_integrity.page_limit": "public",
    "cleanup_orphaned_media.enabled": "public",
    "cleanup_orphaned_media.interval_seconds": "public",
    "cleanup_orphaned_media.startup_delay_seconds": "public",
    "cleanup_orphaned_media.timeout_seconds": "public",
    "cleanup_orphaned_media.candidate_page_limit": "public",
    "cleanup_orphaned_media.claim_batch_limit": "public",
    "cleanup_orphaned_media.claim_retry_seconds": "public",
    "cleanup_orphaned_media.orphaned_warning_threshold": "public",
    "cleanup_expired_temporary_assets.enabled": "public",
    "cleanup_expired_temporary_assets.interval_seconds": "public",
    "cleanup_expired_temporary_assets.startup_delay_seconds": "public",
    "cleanup_expired_temporary_assets.timeout_seconds": "public",
    "cleanup_expired_temporary_assets.batch_size": "public",
    "cleanup_expired_browser_check_users.enabled": "public",
    "cleanup_expired_browser_check_users.interval_seconds": "public",
    "cleanup_expired_browser_check_users.startup_delay_seconds": "public",
    "cleanup_expired_browser_check_users.timeout_seconds": "public",
    "cleanup_expired_browser_check_users.batch_size": "public",
    "cleanup_expired_runtime_records.enabled": "public",
    "cleanup_expired_runtime_records.interval_seconds": "public",
    "cleanup_expired_runtime_records.startup_delay_seconds": "public",
    "cleanup_expired_runtime_records.timeout_seconds": "public",
    "cleanup_expired_runtime_records.batch_limit": "public",
    "cleanup_expired_runtime_records.device_info_retention_days": "public",
    "cleanup_expired_runtime_records.model_lease_retention_days": "public",
    "cleanup_expired_runtime_records.auth_session_retention_days": "public",
    "model_lease_scheduler.enabled": "public",
    "model_lease_scheduler.interval_seconds": "public",
    "model_lease_scheduler.startup_delay_seconds": "public",
    "model_lease_scheduler.timeout_seconds": "public",
}


def _unwrap_model(annotation: object) -> type[BaseModel] | None:
    """Return the nested BaseModel type of a field annotation, if any."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation
    origin = get_origin(annotation)
    if origin is not None:
        for arg in get_args(annotation):
            nested = _unwrap_model(arg)
            if nested is not None:
                return nested
    return None


def _flatten_model_fields(model: type[BaseModel], prefix: str = "") -> set[str]:
    """Flatten a Pydantic model's fields (recursing into nested BaseModels) into dotted paths."""
    paths: set[str] = set()
    for name, field in model.model_fields.items():
        path = f"{prefix}{name}"
        nested_model = _unwrap_model(field.annotation)
        if nested_model is not None:
            paths |= _flatten_model_fields(nested_model, prefix=f"{path}.")
        else:
            paths.add(path)
    return paths


def assert_inventory_matches_actual_fields(inventory: dict[str, str], actual_fields: set[str]) -> None:
    """Assert the inventory's field-path keys exactly match actual_fields.

    Raises AssertionError (via pytest assert rewriting context) listing any
    missing (in actual, not in inventory) or unknown (in inventory, not in
    actual) paths.
    """
    inventory_paths = set(inventory)
    missing = actual_fields - inventory_paths
    unknown = inventory_paths - actual_fields
    assert not missing, f"MaintenanceSettings fields missing from the reviewed inventory: {sorted(missing)}"
    assert not unknown, f"Reviewed inventory references fields that no longer exist: {sorted(unknown)}"


def test_reviewed_inventory_matches_maintenance_settings_fields() -> None:
    actual_fields = _flatten_model_fields(MaintenanceSettings)
    assert_inventory_matches_actual_fields(REVIEWED_MAINTENANCE_FIELD_INVENTORY, actual_fields)


def test_reviewed_inventory_public_set_matches_response_fields() -> None:
    public_paths = {
        path for path, classification in REVIEWED_MAINTENANCE_FIELD_INVENTORY.items() if classification == "public"
    }
    response_fields = _flatten_model_fields(MaintenanceSettingsResponse)
    assert public_paths == response_fields, (
        f"missing from response: {sorted(public_paths - response_fields)}; "
        f"unexpected in response: {sorted(response_fields - public_paths)}"
    )


def test_inventory_comparison_helper_fails_on_a_dropped_response_field() -> None:
    """Prove the comparison has teeth: a truncated response field set must fail the check."""
    full_public_paths = {
        path for path, classification in REVIEWED_MAINTENANCE_FIELD_INVENTORY.items() if classification == "public"
    }
    truncated_response_fields = full_public_paths - {"cleanup_orphaned_media.claim_retry_seconds"}

    with pytest.raises(AssertionError):
        assert_inventory_matches_actual_fields(dict.fromkeys(full_public_paths, "public"), truncated_response_fields)
