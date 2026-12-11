"""Regression coverage for the full E2E operations receipt.

The root, participant, and collection expectations are hand-written literals
here. They are independent of the receipt module's constants and metadata
builder, so mutating the production contract cannot mutate the oracle.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from scripts.packages.test_quality.full_e2e_operations_receipt import (
    build_full_e2e_operations_receipt,
)
from scripts.packages.test_quality.full_e2e_operations_receipt import (
    main as receipt_main,
)
from scripts.packages.test_quality.full_e2e_operations_receipt_models import (
    CONTROLLED_PARTICIPANT_CLASSNAME_PREFIXES,
    EXPECTED_FULL_E2E_TARGET,
    REQUIRED_ROOT_CLASSNAME_PREFIX,
    E2EExecutionMode,
    FullE2EOperationsReceipt,
    MalformedJUnitArtifactError,
    ReceiptOutcome,
    parse_collection_output,
)

EXPECTED_ROOT_PREFIX = "tests.e2e."
EXPECTED_TARGET_ARGS = ["tests/e2e/"]
EXPECTED_XDIST_ARGS = ["-n", "auto", "--dist=loadfile"]
EXPECTED_EXECUTION_MODE = "normal"
EXPECTED_CONTROLLED_PREFIXES = [
    "tests.e2e.chat.test_model_selection_parallel_isolation",
    "tests.e2e.chat.test_model_selection_parallel_isolation_peer",
]
ROOTED_CLASSNAME = "tests.e2e.chat.test_model_selection_isolation"
CONTROLLED_CLASSNAMES = EXPECTED_CONTROLLED_PREFIXES
OFF_ROOT_CLASSNAME = "tests.unit.scripts.test_something"


def _junit_xml(*testcases: str) -> str:
    body = "".join(testcases)
    return f'<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">{body}</testsuite></testsuites>'


def _passing_testcase(classname: str, name: str = "test_case") -> str:
    return f'<testcase classname="{classname}" name="{name}" time="0.1" />'


def _skipped_testcase(classname: str, name: str = "test_case") -> str:
    return (
        f'<testcase classname="{classname}" name="{name}" time="0.1">'
        '<skipped type="pytest.skip" message="skipped">skip body</skipped>'
        "</testcase>"
    )


def _failing_testcase(classname: str, name: str = "test_case") -> str:
    return (
        f'<testcase classname="{classname}" name="{name}" time="0.1">'
        '<failure message="assert failed">traceback</failure>'
        "</testcase>"
    )


def _write(tmp_path: Path, filename: str, content: str) -> Path:
    path = tmp_path / filename
    path.write_text(content, encoding="utf-8")
    return path


def _node_id(classname: str, name: str = "test_case") -> str:
    return f"{classname}::{name}"


def _operations(
    tmp_path: Path,
    *,
    collection_node_ids: list[str],
    target_args: list[str] | None = None,
    xdist_args: list[str] | None = None,
    execution_mode: str = EXPECTED_EXECUTION_MODE,
    junit_sha256: str | None = None,
) -> Path:
    junit_path = tmp_path / "junit.xml"
    return _write(
        tmp_path,
        "operations.json",
        json.dumps(
            {
                "run_id": "run-independent-fixture",
                "target_args": EXPECTED_TARGET_ARGS if target_args is None else target_args,
                "xdist_args": EXPECTED_XDIST_ARGS if xdist_args is None else xdist_args,
                "execution_mode": execution_mode,
                "collection_node_ids": collection_node_ids,
                "junit_sha256": (
                    hashlib.sha256(junit_path.read_bytes()).hexdigest() if junit_sha256 is None else junit_sha256
                ),
            }
        ),
    )


def _valid_fixture(tmp_path: Path) -> tuple[Path, Path]:
    junit = _write(
        tmp_path,
        "junit.xml",
        _junit_xml(
            _passing_testcase(ROOTED_CLASSNAME, "test_a"),
            _skipped_testcase(CONTROLLED_CLASSNAMES[0], "test_m2"),
            _skipped_testcase(CONTROLLED_CLASSNAMES[1], "test_m3"),
        ),
    )
    operations = _operations(
        tmp_path,
        collection_node_ids=[
            _node_id(ROOTED_CLASSNAME, "test_a"),
            _node_id(CONTROLLED_CLASSNAMES[0], "test_m2"),
            _node_id(CONTROLLED_CLASSNAMES[1], "test_m3"),
        ],
    )
    return junit, operations


def test_root_prefix_matches_independent_oracle() -> None:
    assert REQUIRED_ROOT_CLASSNAME_PREFIX == EXPECTED_ROOT_PREFIX


def test_target_and_participant_contract_matches_independent_oracle() -> None:
    assert EXPECTED_FULL_E2E_TARGET == EXPECTED_TARGET_ARGS[0]
    assert list(CONTROLLED_PARTICIPANT_CLASSNAME_PREFIXES) == EXPECTED_CONTROLLED_PREFIXES


def test_parse_collection_output_normalizes_pytest_paths() -> None:
    assert parse_collection_output("tests/e2e/chat/test_example.py::test_one[chromium]\n2 tests collected\n") == [
        "tests.e2e.chat.test_example::test_one[chromium]"
    ]


class TestBuildFullE2EOperationsReceipt:
    def test_normal_full_run_is_valid(self, tmp_path: Path) -> None:
        junit, operations = _valid_fixture(tmp_path)
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt == FullE2EOperationsReceipt(
            outcome=ReceiptOutcome.VALID,
            run_id="run-independent-fixture",
            execution_mode=E2EExecutionMode.NORMAL,
            xdist_args=EXPECTED_XDIST_ARGS,
            junit_sha256=hashlib.sha256(junit.read_bytes()).hexdigest(),
            collected_count=3,
            off_root_node_ids=[],
            non_skipped_controlled_participant_node_ids=[],
            rejection_reasons=[],
        )

    def test_limited_rooted_selection_is_rejected(self, tmp_path: Path) -> None:
        junit = _write(tmp_path, "junit.xml", _junit_xml(_passing_testcase(ROOTED_CLASSNAME)))
        operations = _operations(
            tmp_path,
            collection_node_ids=[_node_id(ROOTED_CLASSNAME)],
            target_args=["tests/e2e/chat/test_multi_tab.py"],
        )
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.REJECTED
        assert any("exact tests/e2e/ root selection" in reason for reason in receipt.rejection_reasons)

    def test_controlled_participants_are_optional_in_normal_runs(self, tmp_path: Path) -> None:
        junit = _write(tmp_path, "junit.xml", _junit_xml(_passing_testcase(ROOTED_CLASSNAME)))
        operations = _operations(tmp_path, collection_node_ids=[_node_id(ROOTED_CLASSNAME)])
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.VALID

    @pytest.mark.parametrize(
        "xdist_args",
        [
            ["-n", "0", "--dist=loadfile"],
            ["-n", "auto", "--dist=each"],
            ["--dist=loadfile"],
            ["-n", "auto"],
            ["-n", "auto", "--dist"],
            ["-n", "auto", "--dist=loadfile", "--dist=each"],
            ["-n", "auto", "--dist", "loadfile", "--dist", "each"],
            ["-n", "auto", "--dist=loadfile", "--dist=loadfile"],
        ],
    )
    def test_non_normal_xdist_topology_is_rejected(self, tmp_path: Path, xdist_args: list[str]) -> None:
        junit = _write(tmp_path, "junit.xml", _junit_xml(_passing_testcase(ROOTED_CLASSNAME)))
        operations = _operations(
            tmp_path,
            collection_node_ids=[_node_id(ROOTED_CLASSNAME)],
            xdist_args=xdist_args,
        )
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.REJECTED
        assert any(
            token in reason
            for reason in receipt.rejection_reasons
            for token in ("xdist", "worker", "distribution", "--dist")
        )

    def test_positive_worker_count_with_loadfile_is_valid(self, tmp_path: Path) -> None:
        junit, operations = _valid_fixture(tmp_path)
        payload = json.loads(operations.read_text(encoding="utf-8"))
        payload["xdist_args"] = ["-n", "28", "--dist=loadfile"]
        operations.write_text(json.dumps(payload), encoding="utf-8")

        receipt = build_full_e2e_operations_receipt(junit, operations)

        assert receipt.outcome is ReceiptOutcome.VALID

    def test_non_normal_execution_mode_is_rejected(self, tmp_path: Path) -> None:
        junit = _write(tmp_path, "junit.xml", _junit_xml(_passing_testcase(ROOTED_CLASSNAME)))
        operations = _operations(
            tmp_path,
            collection_node_ids=[_node_id(ROOTED_CLASSNAME)],
            execution_mode="controlled-xdist",
        )
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.REJECTED
        assert any("execution mode" in reason for reason in receipt.rejection_reasons)

    def test_junit_digest_mismatch_is_rejected(self, tmp_path: Path) -> None:
        junit = _write(tmp_path, "junit.xml", _junit_xml(_passing_testcase(ROOTED_CLASSNAME)))
        operations = _operations(
            tmp_path,
            collection_node_ids=[_node_id(ROOTED_CLASSNAME)],
            junit_sha256="0" * 64,
        )
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.REJECTED
        assert any("digest" in reason for reason in receipt.rejection_reasons)

    def test_duplicate_collection_node_is_rejected(self, tmp_path: Path) -> None:
        junit = _write(tmp_path, "junit.xml", _junit_xml(_passing_testcase(ROOTED_CLASSNAME)))
        operations = _operations(
            tmp_path,
            collection_node_ids=[_node_id(ROOTED_CLASSNAME), _node_id(ROOTED_CLASSNAME)],
        )
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.REJECTED
        assert any("duplicate node ids" in reason for reason in receipt.rejection_reasons)

    def test_duplicate_junit_node_is_rejected(self, tmp_path: Path) -> None:
        junit = _write(
            tmp_path,
            "junit.xml",
            _junit_xml(_passing_testcase(ROOTED_CLASSNAME), _passing_testcase(ROOTED_CLASSNAME)),
        )
        operations = _operations(tmp_path, collection_node_ids=[_node_id(ROOTED_CLASSNAME)])
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.REJECTED
        assert any("duplicate node ids" in reason for reason in receipt.rejection_reasons)

    def test_collection_and_junit_inventory_mismatch_is_rejected(self, tmp_path: Path) -> None:
        junit = _write(tmp_path, "junit.xml", _junit_xml(_passing_testcase(ROOTED_CLASSNAME)))
        operations = _operations(
            tmp_path,
            collection_node_ids=[_node_id(ROOTED_CLASSNAME), _node_id(CONTROLLED_CLASSNAMES[0], "test_m2")],
        )
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.REJECTED
        assert any("inventory and JUnit inventory differ" in reason for reason in receipt.rejection_reasons)

    def test_empty_run_is_rejected(self, tmp_path: Path) -> None:
        junit = _write(tmp_path, "junit.xml", _junit_xml())
        operations = _operations(tmp_path, collection_node_ids=[])
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.REJECTED
        assert any("empty collection inventory" in reason for reason in receipt.rejection_reasons)

    def test_off_root_node_is_rejected(self, tmp_path: Path) -> None:
        junit = _write(
            tmp_path,
            "junit.xml",
            _junit_xml(
                _passing_testcase(ROOTED_CLASSNAME),
                _passing_testcase(OFF_ROOT_CLASSNAME),
                _skipped_testcase(CONTROLLED_CLASSNAMES[0], "test_m2"),
                _skipped_testcase(CONTROLLED_CLASSNAMES[1], "test_m3"),
            ),
        )
        operations = _operations(
            tmp_path,
            collection_node_ids=[
                _node_id(ROOTED_CLASSNAME),
                _node_id(OFF_ROOT_CLASSNAME),
                _node_id(CONTROLLED_CLASSNAMES[0], "test_m2"),
                _node_id(CONTROLLED_CLASSNAMES[1], "test_m3"),
            ],
        )
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.REJECTED
        assert receipt.off_root_node_ids == [_node_id(OFF_ROOT_CLASSNAME)]

    def test_non_skipped_controlled_participant_is_rejected(self, tmp_path: Path) -> None:
        junit = _write(
            tmp_path,
            "junit.xml",
            _junit_xml(
                _passing_testcase(ROOTED_CLASSNAME),
                _passing_testcase(CONTROLLED_CLASSNAMES[0], "test_m2"),
                _skipped_testcase(CONTROLLED_CLASSNAMES[1], "test_m3"),
            ),
        )
        operations = _operations(
            tmp_path,
            collection_node_ids=[
                _node_id(ROOTED_CLASSNAME),
                _node_id(CONTROLLED_CLASSNAMES[0], "test_m2"),
                _node_id(CONTROLLED_CLASSNAMES[1], "test_m3"),
            ],
        )
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.REJECTED
        assert receipt.non_skipped_controlled_participant_node_ids == [_node_id(CONTROLLED_CLASSNAMES[0], "test_m2")]

    def test_failing_controlled_participant_is_also_rejected(self, tmp_path: Path) -> None:
        junit = _write(
            tmp_path,
            "junit.xml",
            _junit_xml(
                _passing_testcase(ROOTED_CLASSNAME),
                _failing_testcase(CONTROLLED_CLASSNAMES[0], "test_m2"),
                _skipped_testcase(CONTROLLED_CLASSNAMES[1], "test_m3"),
            ),
        )
        operations = _operations(
            tmp_path,
            collection_node_ids=[
                _node_id(ROOTED_CLASSNAME),
                _node_id(CONTROLLED_CLASSNAMES[0], "test_m2"),
                _node_id(CONTROLLED_CLASSNAMES[1], "test_m3"),
            ],
        )
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.REJECTED

    def test_missing_classname_is_malformed(self, tmp_path: Path) -> None:
        content = (
            '<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
            '<testcase name="test_case" time="0.1" /></testsuite></testsuites>'
        )
        junit = _write(tmp_path, "junit.xml", content)
        operations = _operations(
            tmp_path,
            collection_node_ids=[
                _node_id(ROOTED_CLASSNAME),
                _node_id(CONTROLLED_CLASSNAMES[0], "test_m2"),
                _node_id(CONTROLLED_CLASSNAMES[1], "test_m3"),
            ],
        )
        with pytest.raises(MalformedJUnitArtifactError, match="missing classname"):
            build_full_e2e_operations_receipt(junit, operations)

    def test_malformed_xml_is_rejected(self, tmp_path: Path) -> None:
        junit = _write(tmp_path, "junit.xml", "not xml")
        operations = _operations(
            tmp_path,
            collection_node_ids=[
                _node_id(ROOTED_CLASSNAME),
                _node_id(CONTROLLED_CLASSNAMES[0], "test_m2"),
                _node_id(CONTROLLED_CLASSNAMES[1], "test_m3"),
            ],
        )
        with pytest.raises(MalformedJUnitArtifactError, match="not well-formed XML"):
            build_full_e2e_operations_receipt(junit, operations)

    def test_missing_file_is_rejected(self, tmp_path: Path) -> None:
        _, operations = _valid_fixture(tmp_path)
        with pytest.raises(MalformedJUnitArtifactError, match="could not be read"):
            build_full_e2e_operations_receipt(tmp_path / "absent.xml", operations)

    def test_error_status_node_is_recognized(self, tmp_path: Path) -> None:
        content = (
            '<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
            f'<testcase classname="{ROOTED_CLASSNAME}" name="test_case" time="0.1">'
            '<error message="boom">traceback</error></testcase>'
            f'<testcase classname="{CONTROLLED_CLASSNAMES[0]}" name="test_m2" time="0.1"><skipped /></testcase>'
            f'<testcase classname="{CONTROLLED_CLASSNAMES[1]}" name="test_m3" time="0.1"><skipped /></testcase>'
            "</testsuite></testsuites>"
        )
        junit = _write(tmp_path, "junit.xml", content)
        operations = _operations(
            tmp_path,
            collection_node_ids=[
                _node_id(ROOTED_CLASSNAME),
                _node_id(CONTROLLED_CLASSNAMES[0], "test_m2"),
                _node_id(CONTROLLED_CLASSNAMES[1], "test_m3"),
            ],
        )
        receipt = build_full_e2e_operations_receipt(junit, operations)
        assert receipt.outcome is ReceiptOutcome.VALID


class TestMain:
    def test_valid_receipt_exits_zero_and_prints_json(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        junit, operations = _valid_fixture(tmp_path)
        monkeypatch.setattr(sys, "argv", ["prog", "--junit-xml", str(junit), "--operations-json", str(operations)])
        assert receipt_main() == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["outcome"] == ReceiptOutcome.VALID.value
        assert payload["run_id"] == "run-independent-fixture"
        assert payload["xdist_args"] == EXPECTED_XDIST_ARGS
        assert payload["collected_count"] == 3

    def test_rejected_receipt_exits_nonzero(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        junit = _write(tmp_path, "junit.xml", _junit_xml(_passing_testcase(ROOTED_CLASSNAME)))
        operations = _operations(
            tmp_path,
            collection_node_ids=[_node_id(ROOTED_CLASSNAME)],
            target_args=["tests/e2e/chat/test_example.py"],
        )
        monkeypatch.setattr(sys, "argv", ["prog", "--junit-xml", str(junit), "--operations-json", str(operations)])
        assert receipt_main() == 1
        payload = json.loads(capsys.readouterr().out)
        assert payload["outcome"] == "rejected"

    def test_malformed_xml_exits_nonzero_on_stderr(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        junit = _write(tmp_path, "junit.xml", "not xml")
        operations = _operations(
            tmp_path,
            collection_node_ids=[
                _node_id(ROOTED_CLASSNAME),
                _node_id(CONTROLLED_CLASSNAMES[0], "test_m2"),
                _node_id(CONTROLLED_CLASSNAMES[1], "test_m3"),
            ],
        )
        monkeypatch.setattr(sys, "argv", ["prog", "--junit-xml", str(junit), "--operations-json", str(operations)])
        assert receipt_main() == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "rejected" in captured.err

    def test_write_operations_metadata_from_collection_output(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        collection_output = _write(
            tmp_path,
            "collection.txt",
            "tests/e2e/chat/test_example.py::test_one[chromium]\n1 test collected\n",
        )
        junit = _write(tmp_path, "junit.xml", _junit_xml(_passing_testcase(ROOTED_CLASSNAME)))
        output = tmp_path / "operations.json"
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--write-operations-json",
                str(output),
                "--run-id",
                "run-1",
                "--collection-output",
                str(collection_output),
                "--junit-xml",
                str(junit),
                "--target-arg",
                str(Path.cwd() / "tests/e2e/"),
                "--xdist-arg=-n",
                "--xdist-arg=auto",
                "--xdist-arg=--dist=loadfile",
            ],
        )
        assert receipt_main() == 0
        payload = json.loads(output.read_text(encoding="utf-8"))
        assert payload["target_args"] == ["tests/e2e/"]
        assert payload["xdist_args"] == EXPECTED_XDIST_ARGS
        assert payload["junit_sha256"] == hashlib.sha256(junit.read_bytes()).hexdigest()
