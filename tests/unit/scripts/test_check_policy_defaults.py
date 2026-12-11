from __future__ import annotations

import json
from pathlib import Path

from scripts.lint.py.architecture.check_policy_defaults import run_check


def _write_policy(root: Path) -> Path:
    policy_path = root / "config/policy/policy-defaults.json"
    policy_path.parent.mkdir(parents=True, exist_ok=True)
    policy_path.write_text(
        json.dumps(
            {
                "blocking_scopes": [
                    "filomesa/usecase/",
                    "filomesa/presentation/",
                    "filomesa/infrastructure/",
                ],
                "source_of_truth_scopes": [
                    "filomesa/domain/constants.py",
                    "filomesa/domain/value_objects/",
                    "filomesa/infrastructure/config/",
                ],
                "policy_name_matchers": [
                    "timeout_seconds",
                    "limit",
                    "retention",
                    "threshold",
                    "seconds",
                    "batch",
                    "grace",
                    "quality",
                    "interval",
                    "delay",
                    "ttl",
                    "expires",
                    "workers",
                    "size",
                ],
                "allowed_literals": [0, 1],
                "exemption": "lint: policy-default-exempt -",
            }
        ),
        encoding="utf-8",
    )
    return policy_path


def _write(root: Path, rel_path: str, source: str) -> None:
    path = root / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source.strip() + "\n", encoding="utf-8")


def _run(root: Path) -> list[str]:
    return [issue.render() for issue in run_check(root=root, policy_path=_write_policy(root))]


def test_rejects_numeric_parameter_default(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "filomesa/usecase/sample.py",
        """
def build(timeout_seconds: float = 30.0) -> None:
    pass
""",
    )

    issues = _run(tmp_path)

    assert len(issues) == 1
    assert "timeout_seconds" in issues[0]
    assert "30.0" in issues[0]


def test_accepts_constant_parameter_default(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "filomesa/usecase/sample.py",
        """
def build(
    stream_inter_chunk_timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT,
) -> None:
    pass
""",
    )

    assert _run(tmp_path) == []


def test_rejects_field_default_literal(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "filomesa/presentation/schemas/sample.py",
        """
from pydantic import BaseModel, Field

class Request(BaseModel):
    timeout_seconds: float = Field(default=30.0)
""",
    )

    issues = _run(tmp_path)

    assert len(issues) == 1
    assert "Field" not in issues[0]
    assert "timeout_seconds" in issues[0]


def test_detects_new_quality_default_in_infrastructure_scope(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "filomesa/infrastructure/media/sample.py",
        """
class Transformer:
    quality: int = 85
""",
    )

    issues = _run(tmp_path)

    assert len(issues) == 1
    assert "quality" in issues[0]
    assert "85" in issues[0]


def test_detects_new_worker_default_in_infrastructure_scope(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "filomesa/infrastructure/media/sample.py",
        """
def build(max_workers: int = 2) -> None:
    pass
""",
    )

    issues = _run(tmp_path)

    assert len(issues) == 1
    assert "max_workers" in issues[0]
    assert "2" in issues[0]


def test_allows_zero_and_one_literals(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "filomesa/usecase/sample.py",
        """
class Request:
    offset: int = 0
    limit: int = 1
""",
    )

    assert _run(tmp_path) == []


def test_ignores_local_counter_initialization(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "filomesa/usecase/sample.py",
        """
def run() -> int:
    processed_count = 0
    batch_size = 200
    return processed_count + batch_size
""",
    )

    assert _run(tmp_path) == []


def test_ignores_source_of_truth_scope(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "filomesa/domain/constants.py",
        """
class Defaults:
    timeout_seconds: float = Field(default=30.0)
""",
    )
    _write(tmp_path, "filomesa/usecase/sample.py", "value = None")

    assert _run(tmp_path) == []


def test_allows_reasoned_exemption(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "filomesa/usecase/sample.py",
        """
class Request:
    timeout_seconds: float = 30.0  # lint: policy-default-exempt - external SDK contract requires this literal
""",
    )

    assert _run(tmp_path) == []


def test_allows_reasoned_infrastructure_exemption(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "filomesa/infrastructure/sample.py",
        """
def request(timeout_seconds: float = 30.0):  # lint: policy-default-exempt - separate CLI contract
    pass
""",
    )

    assert _run(tmp_path) == []


def test_rejects_reasonless_exemption(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "filomesa/usecase/sample.py",
        """
class Request:
    timeout_seconds: float = 30.0  # lint: policy-default-exempt -
""",
    )

    issues = _run(tmp_path)

    assert len(issues) == 2
    assert any("POLICYDEFAULT002" in issue for issue in issues)
    assert any("POLICYDEFAULT001" in issue for issue in issues)


def test_ignores_field_constraints(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "filomesa/presentation/schemas/sample.py",
        """
from pydantic import BaseModel, Field

class Request(BaseModel):
    limit: int = Field(default=DEFAULT_LIMIT, ge=1, le=200)
""",
    )

    assert _run(tmp_path) == []
