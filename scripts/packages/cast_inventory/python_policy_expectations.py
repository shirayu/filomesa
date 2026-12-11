"""Independent literal expectations for the Python cast policy rules."""

from __future__ import annotations

from typing import Final

type PythonPolicyRuleExpectation = tuple[str, str, str, str]

PYTHON_POLICY_EXPECTATIONS: Final[tuple[PythonPolicyRuleExpectation, ...]] = (
    ("sqlalchemy", "CAST-INVENTORY", "allowed", "accept"),
    ("raw_row", "CAST-INVENTORY", "allowed", "accept"),
    ("pydantic_validator", "CAST-INVENTORY", "allowed", "accept"),
    ("external_json", "CAST-INVENTORY", "allowed", "accept"),
    ("semantic_test", "PY-SEM-MIGRATION", "forbidden", "reject"),
    ("protocol_double", "PY-PROTOCOL-DOUBLE", "forbidden", "reject"),
    ("di_singleton", "PY-DI-GENERIC", "forbidden", "reject"),
    ("script_tooling", "CAST-INVENTORY", "allowed", "accept"),
    ("test_narrowing", "PY-TEST-NARROW", "forbidden", "reject"),
    ("production_narrowing", "PY-PROD-NARROW", "forbidden", "reject"),
    ("unresolved", "CAST-INVENTORY", "allowed", "reject"),
)

__all__ = [
    "PYTHON_POLICY_EXPECTATIONS",
    "PythonPolicyRuleExpectation",
]
