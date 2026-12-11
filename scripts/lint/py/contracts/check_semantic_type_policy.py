"""Validate semantic type policy and generated artifact."""

import argparse
import sys
from pathlib import Path

from filomesa.infrastructure.console import rich_console
from scripts.packages.semantic_types.policy import (
    ARTIFACT_PATH,
    FRONTEND_BRANDS_PATH,
    POLICY_CONTRACT_ARTIFACT_PATH,
    POLICY_CONTRACT_DIGEST_PATH,
    POLICY_PATH,
    check_artifact,
    load_policy,
    render_artifact,
    render_frontend_brands,
    render_policy_contract_artifact,
    render_policy_contract_digest,
)


def run_check(
    policy_path: Path = POLICY_PATH,
    artifact_path: Path = ARTIFACT_PATH,
    frontend_brands_path: Path = FRONTEND_BRANDS_PATH,
    policy_contract_path: Path = POLICY_CONTRACT_ARTIFACT_PATH,
    policy_contract_digest_path: Path = POLICY_CONTRACT_DIGEST_PATH,
) -> list[str]:
    return check_artifact(
        policy_path,
        artifact_path,
        frontend_brands_path,
        policy_contract_path,
        policy_contract_digest_path,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--policy-path", type=Path, default=POLICY_PATH)
    parser.add_argument("--artifact-path", type=Path, default=ARTIFACT_PATH)
    parser.add_argument("--frontend-brands-path", type=Path, default=FRONTEND_BRANDS_PATH)
    parser.add_argument("--policy-contract-path", type=Path, default=POLICY_CONTRACT_ARTIFACT_PATH)
    parser.add_argument("--policy-contract-digest-path", type=Path, default=POLICY_CONTRACT_DIGEST_PATH)
    args = parser.parse_args()
    if args.generate:
        artifact = args.artifact_path
        artifact.parent.mkdir(parents=True, exist_ok=True)
        policy = load_policy(args.policy_path)
        artifact.write_text(render_artifact(policy), encoding="utf-8")
        frontend_brands = args.frontend_brands_path
        frontend_brands.parent.mkdir(parents=True, exist_ok=True)
        frontend_brands.write_text(render_frontend_brands(policy), encoding="utf-8")
        rich_console.print_plain(f"Generated {artifact}")
        rich_console.print_plain(f"Generated {frontend_brands}")
        policy_contract = args.policy_contract_path
        policy_contract.parent.mkdir(parents=True, exist_ok=True)
        policy_contract.write_text(render_policy_contract_artifact(), encoding="utf-8")
        rich_console.print_plain(f"Generated {policy_contract}")
        policy_contract_digest = args.policy_contract_digest_path
        policy_contract_digest.parent.mkdir(parents=True, exist_ok=True)
        policy_contract_digest.write_text(render_policy_contract_digest(), encoding="utf-8")
        rich_console.print_plain(f"Generated {policy_contract_digest}")
        return 0
    issues = run_check(
        args.policy_path,
        args.artifact_path,
        args.frontend_brands_path,
        args.policy_contract_path,
        args.policy_contract_digest_path,
    )
    for issue in issues:
        rich_console.print_plain(issue)
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main())
