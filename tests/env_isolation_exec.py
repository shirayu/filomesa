"""Exec a test runner command with host `FILOMESA_` app config stripped.

Usage: `python -m tests.env_isolation_exec -- <command> [args...]`

This is the process-boundary enforcement point for the policy in
`tests/env_isolation.py`: it removes every disallowed `FILOMESA_` environment
variable *before* the wrapped command's process starts, so module-level
imports in the wrapped process (which run before any pytest fixture) never
observe host-inherited app configuration.
"""

from __future__ import annotations

import os
import sys

from tests.env_isolation import blocked_app_config_env_vars

# In the dev container, secret-bootstrap already exports the real SeaweedFS S3
# credentials under the app-config names (FILOMESA_STORAGE__ACCESS_KEY_ID/
# SECRET_ACCESS_KEY; see containers/dev/bootstrap_dev_secrets.sh). Those names
# are stripped below along with the rest of the disallowed FILOMESA_ app
# config, so seed the allow-listed test-specific names
# (FILOMESA_STORAGE_TEST_ACCESS_KEY_ID/SECRET_ACCESS_KEY) from them first when
# the test-specific names are not already set (e.g. by CI or a developer).
_STORAGE_TEST_CREDENTIAL_FALLBACKS = {
    "FILOMESA_STORAGE_TEST_ACCESS_KEY_ID": "FILOMESA_STORAGE__ACCESS_KEY_ID",
    "FILOMESA_STORAGE_TEST_SECRET_ACCESS_KEY": "FILOMESA_STORAGE__SECRET_ACCESS_KEY",
}


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        print("usage: python -m tests.env_isolation_exec -- <command> [args...]", file=sys.stderr)
        return 2

    for test_name, app_config_name in _STORAGE_TEST_CREDENTIAL_FALLBACKS.items():
        if test_name not in os.environ and app_config_name in os.environ:
            os.environ[test_name] = os.environ[app_config_name]

    for name in blocked_app_config_env_vars(dict(os.environ)):
        del os.environ[name]

    os.execvp(argv[0], argv)
    return 0  # unreachable when os.execvp replaces the process; kept for the test double


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
