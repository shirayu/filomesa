"""Real OS process boundary check for tests.env_isolation_exec.

Proves the isolation wrapper actually removes disallowed FILOMESA_ app config
before the wrapped child process starts (not merely that the pure helper
function returns the right list), and that an allowlisted test-infrastructure
input still reaches the child unchanged.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

_SENTINEL_APP_CONFIG_VAR = "FILOMESA_BOOTSTRAP_CONFIG_FILE"
_SENTINEL_APP_CONFIG_VALUE = "/etc/filomesa/host-injected-bootstrap.json"
_ALLOWED_INFRASTRUCTURE_VAR = "FILOMESA_DATABASE_PROVISIONING_URL"
_ALLOWED_INFRASTRUCTURE_VALUE = "postgresql+asyncpg://filomesa:pw@db:5432/filomesa"

_CHILD_PROBE = (
    "import json, os; "
    f"print(json.dumps({{'blocked': os.environ.get({_SENTINEL_APP_CONFIG_VAR!r}), "
    f"'allowed': os.environ.get({_ALLOWED_INFRASTRUCTURE_VAR!r})}}))"
)


def test_wrapper_strips_sentinel_and_keeps_allowed_infrastructure_input() -> None:
    child_env = dict(os.environ)
    child_env[_SENTINEL_APP_CONFIG_VAR] = _SENTINEL_APP_CONFIG_VALUE
    child_env[_ALLOWED_INFRASTRUCTURE_VAR] = _ALLOWED_INFRASTRUCTURE_VALUE

    result = subprocess.run(
        [sys.executable, "-m", "tests.env_isolation_exec", "--", sys.executable, "-c", _CHILD_PROBE],
        env=child_env,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )

    observed = json.loads(result.stdout)
    assert observed == {"blocked": None, "allowed": _ALLOWED_INFRASTRUCTURE_VALUE}
