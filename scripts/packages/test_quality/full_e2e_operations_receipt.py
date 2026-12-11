"""Full E2E operations receipt: validates run-level E2E artifacts.

Consumes the JUnit XML artifact and collection metadata produced by the Taskfile
E2E runner (`tests/e2e/run_e2e.sh`, invoked from `task test:e2e`) and
checks the run-level contract this task owns: the invocation selected exactly
the `tests/e2e/` root, the collection inventory and terminal JUnit inventory are
identical and non-empty, and a normal run did not execute any controlled
model-selection participant. The controlled phase of the headless E2E task
selects those tests explicitly with the required two-worker topology.

This module intentionally does not run pytest or classify individual test
failures. It owns only whether the *run itself* is a valid full-suite root
selection with a real terminal outcome.

Closed models, constants, and artifact parsers live in
`full_e2e_operations_receipt_models.py`; this module owns the receipt-building
decision logic and the CLI.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from . import full_e2e_operations_receipt_models as _receipt_models

__all__ = [
    "build_full_e2e_operations_receipt",
    "main",
]


def build_full_e2e_operations_receipt(
    artifact_path: Path, metadata_path: Path
) -> _receipt_models.FullE2EOperationsReceipt:
    """Build the full E2E receipt from one run-level JUnit artifact.

    `outcome` is `valid` only when the runner metadata proves the exact full-E2E
    root selection and normal loadfile distribution, the metadata collection
    inventory equals the JUnit inventory including multiplicity, the JUnit digest
    matches the metadata produced for this run, every collected node's classname
    is rooted at `tests.e2e.`, and no controlled model-selection participant
    reports a non-`skipped` terminal status when one is explicitly selected in a
    normal run.
    Every other case is `rejected` with reasons recorded; malformed XML or metadata
    raises its respective error rather than being folded into a valid outcome.
    """
    metadata = _receipt_models.load_operations_metadata(metadata_path)
    nodes = _receipt_models.parse_testcases(artifact_path)
    try:
        actual_junit_sha256 = _receipt_models.file_sha256(artifact_path)
    except OSError as exc:
        raise _receipt_models.MalformedJUnitArtifactError(f"{artifact_path}: could not be hashed: {exc}") from exc

    off_root = [
        node.node_id for node in nodes if not node.node_id.startswith(_receipt_models.REQUIRED_ROOT_CLASSNAME_PREFIX)
    ]
    non_skipped_controlled = [
        node.node_id
        for node in nodes
        if node.node_id.startswith(_receipt_models.CONTROLLED_PARTICIPANT_CLASSNAME_PREFIXES)
        and node.status is not _receipt_models.JUnitTerminalStatus.SKIPPED
    ]
    junit_node_ids = [node.node_id for node in nodes]
    collection_node_ids = metadata.collection_node_ids
    collection_counts = Counter(collection_node_ids)
    junit_counts = Counter(junit_node_ids)
    missing_from_junit = sorted((collection_counts - junit_counts).elements())
    missing_from_collection = sorted((junit_counts - collection_counts).elements())
    duplicate_collection = _receipt_models.duplicate_node_ids(collection_node_ids)
    duplicate_junit = _receipt_models.duplicate_node_ids(junit_node_ids)
    reasons: list[str] = []
    if metadata.target_args != [_receipt_models.EXPECTED_FULL_E2E_TARGET]:
        reasons.append(
            "full E2E receipt requires the exact tests/e2e/ root selection; "
            f"received target args {metadata.target_args!r}"
        )
    if metadata.execution_mode is not _receipt_models.E2EExecutionMode.NORMAL:
        reasons.append(f"full E2E receipt requires normal execution mode; received {metadata.execution_mode.value!r}")
    if (xdist_reason := _receipt_models.normal_xdist_rejection_reason(metadata.xdist_args)) is not None:
        reasons.append(xdist_reason)
    if metadata.junit_sha256 != actual_junit_sha256:
        reasons.append(
            "JUnit artifact digest does not match operations metadata: "
            f"metadata={metadata.junit_sha256!r}, actual={actual_junit_sha256!r}"
        )
    if not nodes:
        reasons.append("run collected zero tests; an empty run is not a valid full-suite root selection")
    if not collection_node_ids:
        reasons.append("operations metadata contains an empty collection inventory")
    if off_root:
        reasons.append(f"{len(off_root)} node(s) were collected outside the tests.e2e. root")
    if missing_from_junit or missing_from_collection:
        reasons.append(
            "collection inventory and JUnit inventory differ: "
            f"missing_from_junit={missing_from_junit!r}, "
            f"missing_from_collection={missing_from_collection!r}"
        )
    if duplicate_collection or duplicate_junit:
        reasons.append(
            "collection/JUnit inventory contains duplicate node ids: "
            f"duplicate_collection={duplicate_collection!r}, duplicate_junit={duplicate_junit!r}"
        )
    if non_skipped_controlled:
        reasons.append(
            f"{len(non_skipped_controlled)} controlled model-selection participant(s) "
            "executed in a normal run instead of staying skipped"
        )

    outcome = _receipt_models.ReceiptOutcome.REJECTED if reasons else _receipt_models.ReceiptOutcome.VALID
    return _receipt_models.FullE2EOperationsReceipt(
        outcome=outcome,
        run_id=metadata.run_id,
        execution_mode=metadata.execution_mode,
        xdist_args=metadata.xdist_args,
        junit_sha256=actual_junit_sha256,
        collected_count=len(nodes),
        off_root_node_ids=off_root,
        non_skipped_controlled_participant_node_ids=non_skipped_controlled,
        rejection_reasons=reasons,
    )


def main() -> int:
    """Run the full E2E operations receipt CLI and print the closed result."""
    parser = argparse.ArgumentParser(
        description=(
            "Validate a full E2E run-level JUnit XML artifact: root selection, "
            "non-empty collection, and controlled model-selection participant "
            "exclusion from normal runs."
        )
    )
    parser.add_argument("--junit-xml", type=Path, help="Path to the run-level JUnit XML artifact")
    parser.add_argument("--operations-json", type=Path, help="Path to the runner collection operations metadata")
    parser.add_argument("--write-operations-json", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--run-id", help=argparse.SUPPRESS)
    parser.add_argument("--collection-output", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--xdist-arg", action="append", default=[], help=argparse.SUPPRESS)
    parser.add_argument(
        "--execution-mode",
        choices=[mode.value for mode in _receipt_models.E2EExecutionMode],
        default=_receipt_models.E2EExecutionMode.NORMAL.value,
        help=argparse.SUPPRESS,
    )
    parser.add_argument("--target-arg", action="append", default=[], help=argparse.SUPPRESS)
    arguments = parser.parse_args()

    if arguments.write_operations_json is not None:
        if arguments.run_id is None or arguments.collection_output is None or arguments.junit_xml is None:
            parser.error("--write-operations-json requires --run-id, --collection-output, and --junit-xml")
        try:
            collection_output = arguments.collection_output.read_text(encoding="utf-8")
            metadata = _receipt_models.FullE2EOperationsMetadata(
                run_id=arguments.run_id,
                target_args=[_receipt_models.normalize_target_arg(argument) for argument in arguments.target_arg],
                xdist_args=arguments.xdist_arg,
                execution_mode=_receipt_models.E2EExecutionMode(arguments.execution_mode),
                collection_node_ids=_receipt_models.parse_collection_output(collection_output),
                junit_sha256=_receipt_models.file_sha256(arguments.junit_xml),
            )
            arguments.write_operations_json.write_text(metadata.model_dump_json(indent=2) + "\n", encoding="utf-8")
        except (OSError, _receipt_models.OperationsMetadataError, ValueError) as exc:
            print(f"full E2E operations metadata rejected: {exc}", file=sys.stderr)
            return 1
        return 0

    if arguments.junit_xml is None or arguments.operations_json is None:
        parser.error("--junit-xml and --operations-json are required to validate a receipt")

    try:
        result = build_full_e2e_operations_receipt(arguments.junit_xml, arguments.operations_json)
    except (_receipt_models.MalformedJUnitArtifactError, _receipt_models.OperationsMetadataError) as exc:
        print(f"full E2E operations receipt rejected: {exc}", file=sys.stderr)
        return 1

    print(result.model_dump_json(indent=2))
    if result.outcome is not _receipt_models.ReceiptOutcome.VALID:
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
