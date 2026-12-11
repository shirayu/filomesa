"""Host desktop checks must work without the container-only stdlib modules."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DESKTOP_CHECK = REPO_ROOT / "containers/dev/check_linux_desktop_integration.py"
CONTAINER_ONLY_MODULES = ("argparse", "math", "shutil", "subprocess", "tempfile", "wave")


def test_host_check_does_not_import_container_only_modules(tmp_path: Path) -> None:
    blocked_modules = tmp_path / "blocked-modules"
    blocked_modules.mkdir()
    for module in CONTAINER_ONLY_MODULES:
        (blocked_modules / f"{module}.py").write_text(
            f'raise ImportError("{module} is unavailable in the host runtime")\n',
            encoding="utf-8",
        )

    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()
    env = os.environ.copy()
    env["XDG_RUNTIME_DIR"] = str(runtime_dir)
    env["PYTHONPATH"] = os.pathsep.join(part for part in (str(blocked_modules), env.get("PYTHONPATH", "")) if part)

    result = subprocess.run(
        [sys.executable, str(DESKTOP_CHECK), "--host"],
        capture_output=True,
        check=False,
        env=env,
        text=True,
    )

    assert result.returncode == 1
    assert f"{runtime_dir / 'bus'} is not a socket" in result.stderr
    assert "unavailable in the host runtime" not in result.stderr
