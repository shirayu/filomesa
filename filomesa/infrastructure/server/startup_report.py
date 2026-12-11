"""Safe, internal reports for expected and unexpected startup failures."""

from __future__ import annotations

import traceback
from re import fullmatch
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, ValidationInfo, field_validator, model_validator

from filomesa.domain.errors.codes import ErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import StartupDiagnosticId
from filomesa.domain.value_objects.system_config import CookieSameSite
from filomesa.infrastructure.server.startup_report_actions import default_startup_actions
from filomesa.infrastructure.server.startup_report_contract import (
    StartupActionCondition,
    StartupCheckId,
    StartupDetailKey,
    StartupDisposition,
    StartupFailureKind,
    StartupFailureOrigin,
    StartupMessageKey,
    StartupRemediationAction,
    StartupReportRole,
)


class StartupSafeDetail(BaseModel):
    """One whitelisted detail that is safe for operator output."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: StartupDetailKey
    value: str

    @field_validator("value")
    @classmethod
    def _validate_cookie_detail_value(cls, value: str, info: ValidationInfo) -> str:
        key = info.data.get("key")
        if key is StartupDetailKey.COOKIE_SECURE and value not in {"true", "false"}:
            raise ValueError("cookie_secure detail must use its closed boolean vocabulary")
        if key is StartupDetailKey.COOKIE_SAME_SITE:
            try:
                CookieSameSite(value)
            except ValueError as error:
                raise ValueError("cookie_same_site detail must use its closed vocabulary") from error
        return value


class StartupRemediationStep(BaseModel):
    """One closed remediation action and its safety conditions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    action: StartupRemediationAction
    conditions: tuple[StartupActionCondition, ...] = ()


class StartupFailureReport(BaseModel):
    """Internal startup failure contract with no raw exception payload."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: StartupFailureKind
    origin: StartupFailureOrigin
    disposition: StartupDisposition
    role: StartupReportRole
    error_code: ErrorCode
    message_key: StartupMessageKey
    details: tuple[StartupSafeDetail, ...] = ()
    actions: tuple[StartupRemediationStep, ...] = ()
    check_id: StartupCheckId
    diagnostic_id: StartupDiagnosticId | None = None
    exception_type: str | None = None

    @field_validator("exception_type")
    @classmethod
    def _validate_exception_type(cls, value: str | None) -> str | None:
        if value is not None and fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value) is None:
            raise ValueError("exception_type must contain only a class name")
        return value

    @model_validator(mode="after")
    def _validate_origin_contract(self) -> StartupFailureReport:
        if self.origin is StartupFailureOrigin.UNEXPECTED:
            if self.diagnostic_id is None or self.exception_type is None:
                raise ValueError("unexpected reports require diagnostic identity and exception type")
            if self.error_code is not ServerErrorCode.INTERNAL_ERROR:
                raise ValueError("unexpected reports must use the internal error code")
        elif self.diagnostic_id is not None or self.exception_type is not None:
            raise ValueError("expected reports cannot carry exception identity")
        return self


class StartupReportTransportState(BaseModel):
    """Mutable infrastructure-owned transport for primary and secondary reports."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    primary: StartupFailureReport | None = None
    secondary: tuple[StartupFailureReport, ...] = ()

    def record(self, report: StartupFailureReport) -> None:
        """Record the first fatal primary and preserve ordered secondary failures."""
        if report.role is StartupReportRole.SECONDARY:
            self.secondary = (*self.secondary, report)
            return
        if report.disposition is StartupDisposition.FATAL and self.primary is None:
            self.primary = report


class StartupFailure(AppException, RuntimeError):  # noqa: N818
    """Expected startup failure carrying its safe report across the lifecycle boundary."""

    def __init__(self, report: StartupFailureReport, message: str) -> None:
        self.report = report
        self.cause_identity = "RuntimeError"
        super().__init__(report.error_code, message)


def startup_report_log_fields(report: StartupFailureReport) -> dict[str, str]:
    """Return the closed, raw-exception-free structured log payload."""
    fields = {
        "check_id": report.check_id.value,
        "disposition": report.disposition.value,
        "error_code": report.error_code.value,
        "kind": report.kind.value,
        "origin": report.origin.value,
        "role": report.role.value,
    }
    if report.diagnostic_id is not None:
        fields["diagnostic_id"] = str(report.diagnostic_id)
    if report.exception_type is not None:
        fields["exception_type"] = report.exception_type
    return fields


def safe_startup_traceback(error: BaseException) -> str:
    """Return traceback frames without exception text, locals, or request data.

    Startup reports are intentionally safe for terminal output. This separate
    diagnostic field gives container logs enough source-location context to
    investigate unexpected failures without logging exception messages that
    may contain credentials, URLs, SQL, or provider payloads.
    """
    if error.__traceback__ is None:
        return "<no traceback>"
    frames = traceback.extract_tb(error.__traceback__)
    rendered = "\n".join(f'  File "{frame.filename}", line {frame.lineno}, in {frame.name}' for frame in frames)
    return rendered or "<empty traceback>"


def build_expected_startup_report(
    *,
    kind: StartupFailureKind,
    error_code: ErrorCode,
    message_key: StartupMessageKey,
    check_id: StartupCheckId,
    details: tuple[StartupSafeDetail, ...] = (),
    actions: tuple[StartupRemediationStep, ...] = (),
    disposition: StartupDisposition = StartupDisposition.FATAL,
    role: StartupReportRole = StartupReportRole.PRIMARY,
) -> StartupFailureReport:
    """Build a report for a known, safe operator condition."""
    return StartupFailureReport(
        kind=kind,
        origin=StartupFailureOrigin.EXPECTED,
        disposition=disposition,
        role=role,
        error_code=error_code,
        message_key=message_key,
        details=details,
        actions=actions,
        check_id=check_id,
    )


def build_unexpected_startup_report(
    error: BaseException,
    *,
    kind: StartupFailureKind = StartupFailureKind.INTERNAL,
    check_id: StartupCheckId | None = None,
    details: tuple[StartupSafeDetail, ...] = (),
    disposition: StartupDisposition = StartupDisposition.FATAL,
    role: StartupReportRole = StartupReportRole.PRIMARY,
    diagnostic_id: StartupDiagnosticId | None = None,
) -> StartupFailureReport:
    """Build a safe fallback without copying anything from the exception."""
    return StartupFailureReport(
        kind=kind,
        origin=StartupFailureOrigin.UNEXPECTED,
        disposition=disposition,
        role=role,
        error_code=ServerErrorCode.INTERNAL_ERROR,
        message_key=_message_key_for_kind(kind),
        details=details,
        actions=(StartupRemediationStep(action=StartupRemediationAction.INSPECT_DIAGNOSTIC),),
        check_id=check_id or StartupCheckId(kind.value),
        diagnostic_id=diagnostic_id or uuid4(),
        exception_type=type(error).__name__,
    )


def report_from_exception(
    error: BaseException,
    *,
    kind: StartupFailureKind = StartupFailureKind.INTERNAL,
    check_id: StartupCheckId | None = None,
    details: tuple[StartupSafeDetail, ...] = (),
    role: StartupReportRole = StartupReportRole.PRIMARY,
    disposition: StartupDisposition = StartupDisposition.FATAL,
) -> StartupFailureReport:
    """Convert an exception into the safe report owned by infrastructure."""
    if isinstance(error, StartupFailure):
        return error.report
    if isinstance(error, AppException):
        return _report_from_app_exception(
            error,
            kind=kind,
            check_id=check_id,
            details=details,
            role=role,
            disposition=disposition,
        )
    return build_unexpected_startup_report(
        error,
        kind=kind,
        check_id=check_id,
        details=details,
        role=role,
        disposition=disposition,
    )


def _report_from_app_exception(
    error: AppException,
    *,
    kind: StartupFailureKind,
    check_id: StartupCheckId | None,
    details: tuple[StartupSafeDetail, ...],
    role: StartupReportRole,
    disposition: StartupDisposition,
) -> StartupFailureReport:
    """Map a canonical application error while discarding its free-form message/context."""
    message_key = _message_key_for_kind(kind)
    actions = default_startup_actions(kind)
    return build_expected_startup_report(
        kind=kind,
        error_code=error.error_code,
        message_key=message_key,
        check_id=check_id or StartupCheckId(kind.value),
        details=details,
        actions=actions,
        disposition=disposition,
        role=role,
    )


def _message_key_for_kind(kind: StartupFailureKind) -> StartupMessageKey:
    if kind in (StartupFailureKind.INTERNAL, StartupFailureKind.LIFECYCLE):
        return StartupMessageKey.UNEXPECTED_FAILURE
    return StartupMessageKey(kind.value)


__all__ = [
    "StartupActionCondition",
    "StartupCheckId",
    "StartupDetailKey",
    "StartupDisposition",
    "StartupFailure",
    "StartupFailureKind",
    "StartupFailureOrigin",
    "StartupFailureReport",
    "StartupMessageKey",
    "StartupRemediationAction",
    "StartupRemediationStep",
    "StartupReportRole",
    "StartupReportTransportState",
    "StartupSafeDetail",
    "build_expected_startup_report",
    "build_unexpected_startup_report",
    "default_startup_actions",
    "report_from_exception",
    "safe_startup_traceback",
    "startup_report_log_fields",
]
