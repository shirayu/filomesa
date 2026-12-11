"""Validate generated closed contract widening vocabulary artifacts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from filomesa.infrastructure.console import rich_console
from scripts.packages.closed_contract_widening.contracts import (
    render_json_artifact,
    render_typescript_artifact,
)
from scripts.packages.closed_contract_widening.required_scenarios import (
    render_required_scenarios_json_artifact,
    render_required_scenarios_typescript_artifact,
)

DEFAULT_SCHEMA_PATH = Path("config/schema/closed-contract-widening.gen.json")
DEFAULT_TS_PATH = Path("scripts/lint/ts/contracts/closed-contract-widening/contracts.gen.ts")
DEFAULT_REQUIRED_SCENARIOS_SCHEMA_PATH = Path("config/schema/closed-contract-widening-required-scenarios.gen.json")
DEFAULT_REQUIRED_SCENARIOS_TS_PATH = Path(
    "scripts/lint/ts/contracts/closed-contract-widening/required-scenarios.gen.ts"
)


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _json_matches(path: Path, expected_content: str) -> bool:
    """Compare JSON artifacts by parsed value, not raw text.

    `task build:setup:generate` runs `biome check --write` on these artifacts after
    this script writes them, and biome's array-wrapping rules (short arrays collapse
    to one line) differ from `json.dumps(indent=2)`. A byte-for-byte comparison would
    always call the biome-formatted file stale.
    """
    try:
        return json.loads(path.read_text(encoding="utf-8")) == json.loads(expected_content)
    except json.JSONDecodeError:
        return False


def run_check(
    schema_path: Path = DEFAULT_SCHEMA_PATH,
    ts_path: Path = DEFAULT_TS_PATH,
    required_scenarios_schema_path: Path = DEFAULT_REQUIRED_SCENARIOS_SCHEMA_PATH,
    required_scenarios_ts_path: Path = DEFAULT_REQUIRED_SCENARIOS_TS_PATH,
) -> list[str]:
    json_expected = {
        schema_path: render_json_artifact(),
        required_scenarios_schema_path: render_required_scenarios_json_artifact(),
    }
    ts_expected = {
        ts_path: render_typescript_artifact(),
        required_scenarios_ts_path: render_required_scenarios_typescript_artifact(),
    }
    issues: list[str] = []
    for path, content in json_expected.items():
        if not path.exists():
            issues.append(f"{path}: generated artifact is missing")
        elif not _json_matches(path, content):
            issues.append(f"{path}: generated artifact is stale; run task build:setup:generate")
    for path, content in ts_expected.items():
        if not path.exists():
            issues.append(f"{path}: generated artifact is missing")
        elif path.read_text(encoding="utf-8") != content:
            issues.append(f"{path}: generated artifact is stale; run task build:setup:generate")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--schema-path", type=Path, default=DEFAULT_SCHEMA_PATH)
    parser.add_argument("--ts-path", type=Path, default=DEFAULT_TS_PATH)
    parser.add_argument("--required-scenarios-schema-path", type=Path, default=DEFAULT_REQUIRED_SCENARIOS_SCHEMA_PATH)
    parser.add_argument("--required-scenarios-ts-path", type=Path, default=DEFAULT_REQUIRED_SCENARIOS_TS_PATH)
    args = parser.parse_args()
    if args.generate:
        _write(args.schema_path, render_json_artifact())
        _write(args.ts_path, render_typescript_artifact())
        _write(args.required_scenarios_schema_path, render_required_scenarios_json_artifact())
        _write(args.required_scenarios_ts_path, render_required_scenarios_typescript_artifact())
        rich_console.print_plain(f"Generated {args.schema_path}")
        rich_console.print_plain(f"Generated {args.ts_path}")
        rich_console.print_plain(f"Generated {args.required_scenarios_schema_path}")
        rich_console.print_plain(f"Generated {args.required_scenarios_ts_path}")
        return 0
    issues = run_check(
        args.schema_path, args.ts_path, args.required_scenarios_schema_path, args.required_scenarios_ts_path
    )
    for issue in issues:
        rich_console.print_plain(issue)
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main())
