"""Generate frontend runtime constants for API contracts."""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from scripts.generate.api_contracts.renderers import render_file
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    from renderers import render_file


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate frontend API runtime constants.")
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Output TypeScript file path.",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_file(), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
