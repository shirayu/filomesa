# ruff: noqa

"""Vulture whitelist for reviewed false positives and test-only surfaces.

Protocol keyword-only parameters cannot be renamed with a leading underscore
because structural subtype checking enforces the exact keyword name at call
sites that pass them as keyword arguments.
"""

full_page  # unused variable (tests/conftest.py:29) - _E2EFailurePage.screenshot Protocol param
max_size_kb  # unused variable (tests/unit/scripts/test_check_bundle_size.py:15) - BundleModule Protocol param
package_json_path  # unused variable (tests/unit/scripts/test_check_package_manager_version.py:14) - PackageManagerModule Protocol param
mise_lock_path  # unused variable (tests/unit/scripts/test_check_package_manager_version.py:16) - PackageManagerModule Protocol param

# Attributes assigned on framework-owned objects (ORM rows, app.state, response models) and read by name elsewhere.
password_changed_at  # filomesa/infrastructure/database/repositories/local_credential.py - ORM column assignment
runtime_supervisor_lock  # filomesa/infrastructure/server/lifecycle.py - app.state slot read by the fatal consumer
export_relative_path  # filomesa/presentation/export_archive.py, api/chat_export.py - response model field assignment
route_composition_sealed  # filomesa/presentation/route_composition.py - app.state flag read by name
