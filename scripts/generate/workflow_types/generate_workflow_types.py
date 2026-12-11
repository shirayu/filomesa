"""Generate OpenAPI schema for workflow contract types from backend models."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scripts.generate.workflow_types.openapi import build_openapi_schema
from scripts.generate.workflow_types.ts import render_runtime_contracts_ts


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate workflow OpenAPI schema from backend contracts.")
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Output OpenAPI JSON file path.",
    )
    parser.add_argument(
        "--runtime-output",
        type=Path,
        required=False,
        help="Output TypeScript runtime contract file path.",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    output_path = args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(build_openapi_schema(), indent=2), encoding="utf-8")
    if args.runtime_output is not None:
        args.runtime_output.parent.mkdir(parents=True, exist_ok=True)
        args.runtime_output.write_text(render_runtime_contracts_ts(), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
