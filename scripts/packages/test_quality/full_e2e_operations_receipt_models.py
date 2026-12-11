"""Closed models, constants, and artifact parsers for the full E2E operations receipt.

Split out of `full_e2e_operations_receipt.py` by responsibility: this module owns the
closed vocabulary, the Pydantic contract shapes, and the JUnit/collection-metadata
parsing helpers. `full_e2e_operations_receipt.py` owns the receipt-building decision
logic and the CLI; callers import these names from this module directly.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from enum import StrEnum
from pathlib import Path
from xml.etree import ElementTree

from pydantic import Field

from scripts.packages.task_split_contract.models import StrictModel

#: Root package prefix every collected E2E node's JUnit classname must carry.
REQUIRED_ROOT_CLASSNAME_PREFIX = "tests.e2e."

#: The only selection accepted by the full-suite operations receipt.
EXPECTED_FULL_E2E_TARGET = "tests/e2e/"

#: Controlled model-selection participant node name prefixes that must not run in
#: the normal full-suite task.
CONTROLLED_PARTICIPANT_CLASSNAME_PREFIXES = (
    "tests.e2e.chat.test_model_selection_parallel_isolation",
    "tests.e2e.chat.test_model_selection_parallel_isolation_peer",
)
EXPECTED_XDIST_DISTRIBUTION = "--dist=loadfile"
EXPECTED_JUNIT_SHA256_LENGTH = 64


class JUnitTerminalStatus(StrEnum):
    """Closed vocabulary of terminal statuses this receipt recognizes in a JUnit testcase."""

    PASSED = "passed"
    SKIPPED = "skipped"
    FAILURE = "failure"
    ERROR = "error"


class ReceiptOutcome(StrEnum):
    """Closed vocabulary of receipt outcomes. Never silently converted to a success case."""

    VALID = "valid"
    REJECTED = "rejected"


class E2EExecutionMode(StrEnum):
    """Execution modes accepted by the full-suite operations receipt."""

    NORMAL = "normal"
    CONTROLLED_XDIST = "controlled-xdist"


class CollectedNode(StrictModel):
    """One collected JUnit testcase, reduced to the fields this receipt evaluates."""

    node_id: str
    status: JUnitTerminalStatus


class FullE2EOperationsMetadata(StrictModel):
    """Runner-owned provenance for the collection that produced the JUnit artifact."""

    run_id: str = Field(min_length=1)
    target_args: list[str]
    xdist_args: list[str]
    execution_mode: E2EExecutionMode
    collection_node_ids: list[str]
    junit_sha256: str = Field(min_length=EXPECTED_JUNIT_SHA256_LENGTH, max_length=EXPECTED_JUNIT_SHA256_LENGTH)


class FullE2EOperationsReceipt(StrictModel):
    """Closed full-suite run-level receipt.

    Deliberately excludes source branch/revision and per-node correctness. This
    receipt owns only whether the run itself is a valid full-suite root selection
    with a real terminal outcome.
    """

    outcome: ReceiptOutcome
    run_id: str
    execution_mode: E2EExecutionMode
    xdist_args: list[str]
    junit_sha256: str
    collected_count: int
    off_root_node_ids: list[str] = Field(default_factory=list)
    non_skipped_controlled_participant_node_ids: list[str] = Field(default_factory=list)
    rejection_reasons: list[str] = Field(default_factory=list)


class MalformedJUnitArtifactError(ValueError):
    """Raised when a JUnit artifact cannot be parsed as well-formed JUnit XML."""


class OperationsMetadataError(ValueError):
    """Raised when the runner's collection metadata is malformed."""


def _normalize_collection_node_id(line: str) -> str | None:
    candidate = line.strip()
    if "::" not in candidate or not candidate.startswith("tests/"):
        return None
    path, _, test_name = candidate.partition("::")
    if not path.endswith(".py") or not test_name:
        return None
    module_name = path.removesuffix(".py").replace("/", ".")
    return f"{module_name}::{test_name}"


def parse_collection_output(content: str) -> list[str]:
    """Extract pytest's quiet collection node ids into the receipt identity shape."""
    node_ids = [
        node_id for line in content.splitlines() if (node_id := _normalize_collection_node_id(line)) is not None
    ]
    if not node_ids:
        raise OperationsMetadataError("pytest collection output contained no node ids")
    return node_ids


def load_operations_metadata(metadata_path: Path) -> FullE2EOperationsMetadata:
    try:
        content = metadata_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise OperationsMetadataError(f"{metadata_path}: could not be read: {exc}") from exc
    try:
        return FullE2EOperationsMetadata.model_validate_json(content)
    except (ValueError, TypeError) as exc:
        raise OperationsMetadataError(f"{metadata_path}: invalid operations metadata: {exc}") from exc


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize_target_arg(argument: str) -> str:
    """Normalize the runner's absolute repository path to the contract path."""
    candidate = Path(argument)
    if candidate.is_absolute():
        try:
            relative = candidate.resolve().relative_to(Path.cwd().resolve())
        except ValueError:
            return argument
        argument = relative.as_posix()
    if argument.rstrip("/") == EXPECTED_FULL_E2E_TARGET.rstrip("/"):
        return EXPECTED_FULL_E2E_TARGET
    return argument


def _testcase_status(testcase: ElementTree.Element) -> JUnitTerminalStatus:
    if testcase.find("failure") is not None:
        return JUnitTerminalStatus.FAILURE
    if testcase.find("error") is not None:
        return JUnitTerminalStatus.ERROR
    if testcase.find("skipped") is not None:
        return JUnitTerminalStatus.SKIPPED
    return JUnitTerminalStatus.PASSED


def parse_testcases(artifact_path: Path) -> list[CollectedNode]:
    try:
        content = artifact_path.read_bytes()
    except OSError as exc:
        raise MalformedJUnitArtifactError(f"{artifact_path}: could not be read: {exc}") from exc

    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise MalformedJUnitArtifactError(f"{artifact_path}: not well-formed XML: {exc}") from exc

    nodes: list[CollectedNode] = []
    for testcase in root.iter("testcase"):
        classname = testcase.get("classname")
        name = testcase.get("name")
        if not classname or not name:
            raise MalformedJUnitArtifactError(f"{artifact_path}: testcase missing classname or name attribute")
        nodes.append(CollectedNode(node_id=f"{classname}::{name}", status=_testcase_status(testcase)))
    return nodes


def duplicate_node_ids(node_ids: list[str]) -> list[str]:
    return sorted(node_id for node_id, count in Counter(node_ids).items() if count > 1)


def normal_xdist_rejection_reason(xdist_args: list[str]) -> str | None:
    if xdist_args.count("-n") != 1:
        return "full E2E receipt requires exactly one -n worker argument"
    worker_index = xdist_args.index("-n") + 1
    if worker_index >= len(xdist_args):
        return "full E2E receipt requires a value after -n"
    worker_value = xdist_args[worker_index]
    if worker_value != "auto":
        try:
            worker_count = int(worker_value)
        except ValueError:
            return f"full E2E receipt requires -n auto or a positive worker count; received {worker_value!r}"
        if worker_count <= 0:
            return f"full E2E receipt requires a positive worker count; received {worker_count}"

    distribution_values: list[str] = []
    argument_index = 0
    while argument_index < len(xdist_args):
        argument = xdist_args[argument_index]
        if argument == "--dist":
            if argument_index + 1 >= len(xdist_args):
                return "full E2E receipt requires a value after --dist"
            distribution_values.append(xdist_args[argument_index + 1])
            argument_index += 2
            continue
        if argument.startswith("--dist="):
            distribution_values.append(argument.removeprefix("--dist="))
        argument_index += 1

    if len(distribution_values) != 1:
        return f"full E2E receipt requires exactly one --dist distribution argument; received xdist args {xdist_args!r}"
    if distribution_values[0] != EXPECTED_XDIST_DISTRIBUTION.removeprefix("--dist="):
        return (
            f"full E2E receipt requires {EXPECTED_XDIST_DISTRIBUTION!r}; "
            f"received distribution {distribution_values[0]!r}"
        )
    return None
