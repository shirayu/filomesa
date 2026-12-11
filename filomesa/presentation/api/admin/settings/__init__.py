"""Admin system settings endpoints, split by responsibility across this package."""
# lint: compat-export-ok - presentation router module; tests patch these names on this module path

from filomesa.infrastructure.logging import setup_logging
from filomesa.infrastructure.server.maintenance_runtime import apply_maintenance_runtime_settings
from filomesa.infrastructure.server.media_runtime import apply_export_runtime_settings, apply_media_runtime_settings
from filomesa.presentation.api.admin.settings._response_builders import (
    build_database_settings_response as _build_database_settings_response,
)
from filomesa.presentation.api.admin.settings._response_builders import (
    build_media_settings_response as _build_media_settings_response,
)
from filomesa.presentation.api.admin.settings._response_builders import (
    build_system_settings_response as _build_system_settings_response,
)
from filomesa.presentation.api.admin.settings._response_builders import (
    get_admin_settings_update_lock as _get_admin_settings_update_lock,
)
from filomesa.presentation.api.admin.settings._router import (
    get_system_settings,
    router,
    update_llm_provider_settings,
    update_maintenance_settings,
    update_media_settings,
    update_model_selector_settings,
    update_system_config_internal,
)
from filomesa.presentation.api.admin.settings._router_export import update_export_limit_settings

__all__ = [
    "_build_database_settings_response",
    "_build_media_settings_response",
    "_build_system_settings_response",
    "_get_admin_settings_update_lock",
    "apply_media_runtime_settings",
    "apply_export_runtime_settings",
    "apply_maintenance_runtime_settings",
    "get_system_settings",
    "router",
    "setup_logging",
    "update_llm_provider_settings",
    "update_export_limit_settings",
    "update_media_settings",
    "update_maintenance_settings",
    "update_model_selector_settings",
    "update_system_config_internal",
]
