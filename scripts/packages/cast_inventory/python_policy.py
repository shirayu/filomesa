"""Independent, count-free policy for Python cast inventory rows."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum
from typing import cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError

import scripts.packages.cast_inventory.python_inventory as python_inventory

from .python_inventory import PYTHON_CATEGORIES
from .python_policy_expectations import (
    PYTHON_POLICY_EXPECTATIONS,
    PythonPolicyRuleExpectation,
)


class PolicyDisposition(StrEnum):
    ALLOWED = "allowed"
    FORBIDDEN = "forbidden"


class PolicyDecision(StrEnum):
    ACCEPT = "accept"
    REJECT = "reject"


class PythonPolicyRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    category: str = Field(min_length=1)
    owner_item: str = Field(min_length=1)
    disposition: PolicyDisposition
    decision: PolicyDecision


class PythonPolicyRow(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    id: str = Field(min_length=1)
    category: str = Field(min_length=1)
    owner_item: str = Field(min_length=1)
    disposition: PolicyDisposition
    target_resolution: None = None


PYTHON_POLICY: tuple[PythonPolicyRule, ...] = (
    PythonPolicyRule(
        category="sqlalchemy",
        owner_item="CAST-INVENTORY",
        disposition=PolicyDisposition.ALLOWED,
        decision=PolicyDecision.ACCEPT,
    ),
    PythonPolicyRule(
        category="raw_row",
        owner_item="CAST-INVENTORY",
        disposition=PolicyDisposition.ALLOWED,
        decision=PolicyDecision.ACCEPT,
    ),
    PythonPolicyRule(
        category="pydantic_validator",
        owner_item="CAST-INVENTORY",
        disposition=PolicyDisposition.ALLOWED,
        decision=PolicyDecision.ACCEPT,
    ),
    PythonPolicyRule(
        category="external_json",
        owner_item="CAST-INVENTORY",
        disposition=PolicyDisposition.ALLOWED,
        decision=PolicyDecision.ACCEPT,
    ),
    PythonPolicyRule(
        category="semantic_test",
        owner_item="PY-SEM-MIGRATION",
        disposition=PolicyDisposition.FORBIDDEN,
        decision=PolicyDecision.REJECT,
    ),
    PythonPolicyRule(
        category="protocol_double",
        owner_item="PY-PROTOCOL-DOUBLE",
        disposition=PolicyDisposition.FORBIDDEN,
        decision=PolicyDecision.REJECT,
    ),
    PythonPolicyRule(
        category="di_singleton",
        owner_item="PY-DI-GENERIC",
        disposition=PolicyDisposition.FORBIDDEN,
        decision=PolicyDecision.REJECT,
    ),
    PythonPolicyRule(
        category="script_tooling",
        owner_item="CAST-INVENTORY",
        disposition=PolicyDisposition.ALLOWED,
        decision=PolicyDecision.ACCEPT,
    ),
    PythonPolicyRule(
        category="test_narrowing",
        owner_item="PY-TEST-NARROW",
        disposition=PolicyDisposition.FORBIDDEN,
        decision=PolicyDecision.REJECT,
    ),
    PythonPolicyRule(
        category="production_narrowing",
        owner_item="PY-PROD-NARROW",
        disposition=PolicyDisposition.FORBIDDEN,
        decision=PolicyDecision.REJECT,
    ),
    PythonPolicyRule(
        category="unresolved",
        owner_item="CAST-INVENTORY",
        disposition=PolicyDisposition.ALLOWED,
        decision=PolicyDecision.REJECT,
    ),
)

_RULES = {rule.category: rule for rule in PYTHON_POLICY}


def validate_python_live_policy(rows: Iterable[Mapping[str, object]]) -> list[str]:
    """Return policy findings for current source using only allowed/forbidden input."""
    issues: list[str] = []
    seen: set[str] = set()
    for raw in rows:
        try:
            row = PythonPolicyRow.model_validate(raw)
        except ValidationError as error:
            issues.append(f"malformed Python policy row: {error}")
            continue
        if row.id in seen:
            issues.append(f"duplicate Python policy row: {row.id}")
        seen.add(row.id)
        rule = _RULES.get(row.category)
        if rule is None:
            issues.append(f"unknown Python policy category: {row.category}")
            continue
        if row.owner_item != rule.owner_item or row.disposition is not rule.disposition:
            issues.append(f"Python policy mismatch for {row.id}: {row.category}")
        elif rule.decision is PolicyDecision.REJECT:
            issues.append(f"Python policy rejects {row.disposition} category for {row.id}: {row.category}")
    issues.extend(validate_python_live_policy_rules(PYTHON_POLICY))
    return issues


def validate_python_policy_rules(
    rules: Iterable[PythonPolicyRule],
) -> list[str]:
    rule_list = list(rules)
    categories = [rule.category for rule in rule_list]
    issues = ["Python policy contains duplicate categories"] if len(categories) != len(set(categories)) else []
    missing = sorted(set(PYTHON_CATEGORIES) - set(categories))
    unknown = sorted(set(categories) - set(PYTHON_CATEGORIES))
    if missing:
        issues.append(f"Python policy is missing extractor categories: {missing}")
    if unknown:
        issues.append(f"Python policy has unknown categories: {unknown}")
    expected_categories = {expectation[0] for expectation in PYTHON_POLICY_EXPECTATIONS}
    expected_missing = sorted(set(PYTHON_CATEGORIES) - expected_categories)
    expected_unknown = sorted(expected_categories - set(PYTHON_CATEGORIES))
    if expected_missing:
        issues.append(f"Python policy expectations are missing extractor categories: {expected_missing}")
    if expected_unknown:
        issues.append(f"Python policy expectations have unknown categories: {expected_unknown}")
    expected_by_category = {expectation[0]: expectation for expectation in PYTHON_POLICY_EXPECTATIONS}
    actual_by_category = {rule.category: _python_policy_rule_signature(rule) for rule in rule_list}
    for category in sorted(set(expected_by_category) | set(actual_by_category)):
        expected = expected_by_category.get(category)
        actual = actual_by_category.get(category)
        if expected != actual:
            issues.append(f"Python policy rule mismatch for {category}: expected {expected}, actual {actual}")
    unresolved_rules = [rule for rule in rule_list if rule.category == "unresolved"]
    if len(unresolved_rules) != 1 or unresolved_rules[0].decision is not PolicyDecision.REJECT:
        issues.append("Python unresolved policy must reject")
    return issues


def validate_python_live_policy_rules(
    rules: Iterable[PythonPolicyRule],
    *,
    extractor_contracts: Iterable[object] | None = None,
) -> list[str]:
    """Validate live policy rules together with the extractor category contract."""
    rule_list = list(rules)
    issues = validate_python_policy_rules(rule_list)
    actual_by_category = {rule.category: _python_policy_rule_signature(rule) for rule in rule_list}
    issues.extend(
        _validate_extractor_category_contract(
            python_inventory.EXTRACTOR_CATEGORY_CONTRACTS if extractor_contracts is None else extractor_contracts,
            actual_by_category,
        )
    )
    return issues


def _validate_extractor_category_contract(
    contracts: Iterable[object],
    policy_rules: Mapping[str, PythonPolicyRuleExpectation],
) -> list[str]:
    issues: list[str] = []
    actual: list[tuple[str, str, str]] = []
    for row in contracts:
        if not isinstance(row, tuple):
            issues.append("Python extractor category contract has a malformed row")
            continue
        try:
            category, contract = cast(tuple[object, object], row)
        except ValueError:
            issues.append("Python extractor category contract has a malformed row")
            continue
        category_name: str | None = (
            category.value
            if isinstance(category, python_inventory.Category)
            else category
            if isinstance(category, str)
            else None
        )
        owner_item = getattr(contract, "owner_item", None)
        disposition = getattr(contract, "disposition", None)
        if (
            not isinstance(category_name, str)
            or not isinstance(owner_item, str)
            or not isinstance(disposition, python_inventory.Disposition)
        ):
            issues.append("Python extractor category contract has a malformed row")
            continue
        actual.append((category_name, owner_item, disposition.value))

    actual_categories = [row[0] for row in actual]
    if len(actual_categories) != len(set(actual_categories)):
        issues.append("Python extractor category contract contains duplicate categories")
    missing = sorted(set(PYTHON_CATEGORIES) - set(actual_categories))
    unknown = sorted(set(actual_categories) - set(PYTHON_CATEGORIES))
    if missing:
        issues.append(f"Python extractor category contract is missing categories: {missing}")
    if unknown:
        issues.append(f"Python extractor category contract has unknown categories: {unknown}")

    expected_extractor_contracts = tuple(expectation[:3] for expectation in PYTHON_POLICY_EXPECTATIONS)
    expected_categories = [expectation[0] for expectation in expected_extractor_contracts]
    if len(expected_categories) != len(set(expected_categories)):
        issues.append("Python extractor category expectations contain duplicate categories")
    expected_missing = sorted(set(PYTHON_CATEGORIES) - set(expected_categories))
    expected_unknown = sorted(set(expected_categories) - set(PYTHON_CATEGORIES))
    if expected_missing:
        issues.append(f"Python extractor category expectations are missing categories: {expected_missing}")
    if expected_unknown:
        issues.append(f"Python extractor category expectations have unknown categories: {expected_unknown}")

    actual_by_category = {row[0]: row for row in actual}
    expected_by_category = {row[0]: row for row in expected_extractor_contracts}
    for category in sorted(set(actual_by_category) | set(expected_by_category)):
        expected = expected_by_category.get(category)
        actual_row = actual_by_category.get(category)
        if expected != actual_row:
            issues.append(
                f"Python extractor category contract mismatch for {category}: expected {expected}, actual {actual_row}"
            )
        policy_rule = policy_rules.get(category)
        if actual_row is not None and policy_rule is not None and actual_row != policy_rule[:3]:
            issues.append(
                f"Python extractor and policy mismatch for {category}: extractor={actual_row}, policy={policy_rule[:3]}"
            )
    return issues


def _python_policy_rule_signature(rule: PythonPolicyRule) -> PythonPolicyRuleExpectation:
    return (rule.category, rule.owner_item, str(rule.disposition), str(rule.decision))


def policy_rule(category: str) -> PythonPolicyRule | None:
    return _RULES.get(category)


__all__ = [
    "PYTHON_POLICY",
    "PolicyDecision",
    "PolicyDisposition",
    "PythonPolicyRow",
    "PythonPolicyRule",
    "policy_rule",
    "validate_python_live_policy",
    "validate_python_live_policy_rules",
    "validate_python_policy_rules",
]
