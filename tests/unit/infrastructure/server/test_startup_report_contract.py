"""Acceptance contract for startup failure reports."""

from importlib import import_module
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from pydantic import ValidationError

from tests.unit.infrastructure.server.startup_report_contract_fixture import (
    EXPECTED_ACTION_CONDITIONS,
    EXPECTED_FAILURE_KINDS,
    EXPECTED_FAILURE_ORIGINS,
    EXPECTED_REMEDIATION_ACTIONS,
    EXPECTED_REPORT_ROLES,
    EXPECTED_REPORTS,
    EXPECTED_SCENARIOS_BY_KIND,
    EXPECTED_STARTUP_DISPOSITIONS,
    RELOAD_TRANSPORT_SCENARIO_ID,
    ExpectedStartupReport,
)


def _payload(case: ExpectedStartupReport) -> dict[str, Any]:
    return {
        "kind": case.kind,
        "origin": case.origin,
        "disposition": case.disposition,
        "role": case.role,
        "error_code": case.code.value,
        "message_key": case.message_key,
        "details": [{"key": key, "value": value} for key, value in case.details],
        "actions": [{"action": step.action, "conditions": list(step.conditions)} for step in case.actions],
        "check_id": case.kind,
        "diagnostic_id": str(case.diagnostic_token) if case.diagnostic_token is not None else None,
        "exception_type": case.expected_exception_type,
    }


def _startup_report_module() -> Any:
    return import_module("filomesa.infrastructure.server.startup_report")


def test_independent_fixture_covers_the_audited_scenario_inventory() -> None:
    scenario_ids = [scenario_id for values in EXPECTED_SCENARIOS_BY_KIND.values() for scenario_id in values]

    assert set(EXPECTED_SCENARIOS_BY_KIND) == EXPECTED_FAILURE_KINDS
    assert {case.kind for case in EXPECTED_REPORTS} == EXPECTED_FAILURE_KINDS
    assert len(scenario_ids) == 38
    assert len(set(scenario_ids)) == 38
    assert RELOAD_TRANSPORT_SCENARIO_ID not in scenario_ids
    assert len(scenario_ids) + 1 == 39


def test_closed_startup_report_vocabularies_match_the_independent_fixture() -> None:
    module = _startup_report_module()

    assert {item.value for item in module.StartupFailureKind} == EXPECTED_FAILURE_KINDS
    assert {item.value for item in module.StartupFailureOrigin} == EXPECTED_FAILURE_ORIGINS
    assert {item.value for item in module.StartupDisposition} == EXPECTED_STARTUP_DISPOSITIONS
    assert {item.value for item in module.StartupReportRole} == EXPECTED_REPORT_ROLES
    assert {item.value for item in module.StartupRemediationAction} == EXPECTED_REMEDIATION_ACTIONS
    assert {item.value for item in module.StartupActionCondition} == EXPECTED_ACTION_CONDITIONS


@pytest.mark.parametrize("case", EXPECTED_REPORTS, ids=lambda case: case.kind)
def test_report_serialization_matches_independent_expected(case: ExpectedStartupReport) -> None:
    report = _startup_report_module().StartupFailureReport.model_validate(_payload(case))

    assert report.model_dump(mode="json") == _payload(case)


def test_unexpected_report_requires_diagnostic_identity_and_exception_type() -> None:
    unexpected = next(case for case in EXPECTED_REPORTS if case.origin == "unexpected")
    payload = _payload(unexpected)
    payload["diagnostic_id"] = None
    payload["exception_type"] = None

    with pytest.raises(ValidationError):
        _startup_report_module().StartupFailureReport.model_validate(payload)


def test_expected_report_rejects_exception_identity() -> None:
    expected = next(case for case in EXPECTED_REPORTS if case.origin == "expected")
    payload = _payload(expected)
    payload["diagnostic_id"] = "12345678-1234-5678-1234-567812345678"
    payload["exception_type"] = "RuntimeError"

    with pytest.raises(ValidationError):
        _startup_report_module().StartupFailureReport.model_validate(payload)


def test_report_rejects_an_invalid_exception_type_name() -> None:
    unexpected = next(case for case in EXPECTED_REPORTS if case.origin == "unexpected")
    payload = _payload(unexpected)
    payload["exception_type"] = "RuntimeError; secrets"

    with pytest.raises(ValidationError):
        _startup_report_module().StartupFailureReport.model_validate(payload)


@pytest.mark.parametrize("value", ["true", "false"])
def test_cookie_secure_detail_accepts_only_closed_boolean_values(value: str) -> None:
    module = _startup_report_module()

    detail = module.StartupSafeDetail(key=module.StartupDetailKey.COOKIE_SECURE, value=value)

    assert detail.value == value


def test_cookie_secure_detail_rejects_values_outside_closed_boolean_vocabulary() -> None:
    module = _startup_report_module()

    with pytest.raises(ValidationError, match="cookie_secure detail"):
        module.StartupSafeDetail(key=module.StartupDetailKey.COOKIE_SECURE, value="yes")


@pytest.mark.parametrize("value", ["lax", "strict", "none"])
def test_cookie_same_site_detail_accepts_closed_vocabulary(value: str) -> None:
    module = _startup_report_module()

    detail = module.StartupSafeDetail(key=module.StartupDetailKey.COOKIE_SAME_SITE, value=value)

    assert detail.value == value


def test_cookie_same_site_detail_rejects_values_outside_closed_vocabulary() -> None:
    module = _startup_report_module()

    with pytest.raises(ValidationError, match="cookie_same_site detail"):
        module.StartupSafeDetail(key=module.StartupDetailKey.COOKIE_SAME_SITE, value="strict; secure")


def test_unexpected_report_rejects_non_internal_error_code() -> None:
    unexpected = next(case for case in EXPECTED_REPORTS if case.origin == "unexpected")
    payload = _payload(unexpected)
    payload["error_code"] = "error.database.connectionError"

    with pytest.raises(ValidationError):
        _startup_report_module().StartupFailureReport.model_validate(payload)


def test_transport_preserves_first_primary_and_orders_secondary_reports() -> None:
    module = _startup_report_module()
    first_case = next(case for case in EXPECTED_REPORTS if case.role == "primary" and case.origin == "unexpected")
    replacement_case = next(case for case in EXPECTED_REPORTS if case.role == "primary" and case.origin == "expected")
    secondary_case = next(case for case in EXPECTED_REPORTS if case.role == "secondary")
    first = module.StartupFailureReport.model_validate(_payload(first_case))
    replacement = module.StartupFailureReport.model_validate(_payload(replacement_case))
    secondary = module.StartupFailureReport.model_validate(_payload(secondary_case))
    transport = module.StartupReportTransportState()

    transport.record(first)
    transport.record(secondary)
    transport.record(replacement)

    assert transport.primary == first
    assert transport.secondary == (secondary,)


def test_secondary_report_cannot_be_promoted_to_primary() -> None:
    module = _startup_report_module()
    secondary_case = next(case for case in EXPECTED_REPORTS if case.role == "secondary")
    secondary = module.StartupFailureReport.model_validate(_payload(secondary_case))
    transport = module.StartupReportTransportState()

    transport.record(secondary)

    assert transport.primary is None
    assert transport.secondary == (secondary,)


def test_unexpected_safe_log_fields_are_closed_and_exclude_raw_exception_data() -> None:
    module = _startup_report_module()
    unexpected = next(case for case in EXPECTED_REPORTS if case.origin == "unexpected")
    report = module.StartupFailureReport.model_validate(_payload(unexpected))

    assert module.startup_report_log_fields(report) == {
        "check_id": unexpected.kind,
        "diagnostic_id": str(unexpected.diagnostic_token),
        "disposition": unexpected.disposition,
        "error_code": unexpected.code.value,
        "exception_type": unexpected.expected_exception_type,
        "kind": unexpected.kind,
        "origin": unexpected.origin,
        "role": unexpected.role,
    }


def test_safe_startup_traceback_keeps_frames_but_excludes_exception_text() -> None:
    module = _startup_report_module()
    secret = "postgresql+asyncpg://user:secret-password@db/app"

    def _raise() -> None:
        raise RuntimeError(secret)

    rendered = ""
    try:
        _raise()
    except RuntimeError as error:
        rendered = module.safe_startup_traceback(error)

    assert "_raise" in rendered
    assert "secret-password" not in rendered
    assert secret not in rendered


def test_safe_startup_traceback_reports_an_exception_without_traceback() -> None:
    assert _startup_report_module().safe_startup_traceback(RuntimeError("no traceback")) == "<no traceback>"


@pytest.mark.parametrize(
    "case",
    tuple(case for case in EXPECTED_REPORTS if case.origin == "unexpected"),
    ids=lambda case: case.scenario_key,
)
def test_unexpected_builder_matches_independent_message_key_expected(case: ExpectedStartupReport) -> None:
    module = _startup_report_module()
    report = module.build_unexpected_startup_report(
        RuntimeError("raw exception must not be copied"),
        kind=module.StartupFailureKind(case.kind),
        check_id=module.StartupCheckId(case.kind),
        details=tuple(module.StartupSafeDetail(key=key, value=value) for key, value in case.details),
        disposition=module.StartupDisposition(case.disposition),
        role=module.StartupReportRole(case.role),
        diagnostic_id=case.diagnostic_token or UUID("12345678-1234-5678-1234-567812345678"),
    )

    assert report.message_key.value == case.message_key


@pytest.mark.parametrize(
    "case",
    tuple(case for case in EXPECTED_REPORTS if case.scenario_key in {"STARTUP-DB-001", "STARTUP-DB-002"}),
    ids=lambda case: case.scenario_key,
)
@pytest.mark.asyncio
async def test_database_startup_mapping_matches_independent_expected(case: ExpectedStartupReport) -> None:
    manager = MagicMock()
    manager.check_database_connection = AsyncMock(return_value=case.kind != "database_connection")
    manager.check_installation_state = AsyncMock(return_value=None)

    result = await import_module(
        "filomesa.infrastructure.server.startup_database_readiness"
    ).get_database_startup_failure(manager)

    assert result is not None
    report, _ = result
    assert report.kind.value == case.kind
    assert report.origin.value == case.origin
    assert report.disposition.value == case.disposition
    assert report.role.value == case.role
    assert report.error_code == case.code
    assert report.message_key.value == case.message_key
    assert tuple((detail.key.value, detail.value) for detail in report.details) == case.details
    assert tuple(
        (step.action.value, tuple(condition.value for condition in step.conditions)) for step in report.actions
    ) == tuple((step.action, step.conditions) for step in case.actions)
