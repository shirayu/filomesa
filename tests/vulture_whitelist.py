# ruff: noqa

"""Vulture whitelist for test-only Protocol stubs.

Protocol keyword-only parameters cannot be renamed with a leading underscore
because structural subtype checking enforces the exact keyword name at call
sites that pass them as keyword arguments.
"""

full_page  # unused variable (tests/conftest.py:29) - _E2EFailurePage.screenshot Protocol param
max_size_kb  # unused variable (tests/unit/scripts/test_check_bundle_size.py:15) - BundleModule Protocol param
package_json_path  # unused variable (tests/unit/scripts/test_check_package_manager_version.py:14) - PackageManagerModule Protocol param
mise_lock_path  # unused variable (tests/unit/scripts/test_check_package_manager_version.py:16) - PackageManagerModule Protocol param
