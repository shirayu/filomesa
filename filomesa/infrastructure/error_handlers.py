"""Translate application errors into HTTP exceptions and status codes."""

from http import HTTPStatus
from typing import Final

from fastapi import HTTPException

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.occurrence import ErrorOccurrenceContext
from filomesa.domain.errors.response import ErrorDebugDetails, ErrorResponseData
from filomesa.infrastructure.error_context import get_current_error_occurrence_context

# HTTP status code mapping for all error codes
HTTP_STATUS_MAP: Final[dict[str, int]] = {
    # Authentication errors
    "error.auth.invalidCredentials": HTTPStatus(401),
    "error.auth.userInactive": HTTPStatus(403),
    "error.auth.tokenInvalid": HTTPStatus(401),
    "error.auth.tokenExpired": HTTPStatus(401),
    "error.auth.tokenMissing": HTTPStatus(401),
    "error.auth.csrfTokenMissing": HTTPStatus(403),
    "error.auth.csrfTokenInvalid": HTTPStatus(403),
    "error.auth.userNotFound": HTTPStatus(403),
    "error.auth.userIdMissing": HTTPStatus(401),
    "error.auth.loginResponseInvalid": HTTPStatus(401),
    "error.auth.loginSessionMissing": HTTPStatus(401),
    "error.auth.sessionNotFound": HTTPStatus(404),
    "error.auth.passwordServiceBusy": HTTPStatus(429),
    "error.auth.loginThrottled": HTTPStatus(429),
    "error.auth.adminSelfOperationForbidden": HTTPStatus(403),
    "error.auth.apiKeyInvalid": HTTPStatus(401),
    "error.auth.apiKeyExpired": HTTPStatus(401),
    "error.auth.apiKeyInactive": HTTPStatus(401),
    "error.auth.apiKeyNotFound": HTTPStatus(401),
    "error.auth.apiKeyNameRequired": HTTPStatus(422),
    "error.auth.apiKeyScopeInvalid": HTTPStatus(422),
    "error.auth.apiKeyLimitExceeded": HTTPStatus(403),
    # Chat errors
    "error.chat.general": HTTPStatus(500),
    "error.chat.contextSizeExceeded": HTTPStatus(400),
    "error.chat.modelUnavailable": HTTPStatus(502),
    "error.chat.inferencePaused": HTTPStatus(503),
    "error.chat.sessionNotFound": HTTPStatus(404),
    "error.chat.sessionRevisionConflict": HTTPStatus(409),
    "error.chat.messageNotFound": HTTPStatus(404),
    "error.chat.messageDeleteFailed": HTTPStatus(500),
    "error.chat.invalidParentRelationship": HTTPStatus(422),
    "error.chat.circularReferenceDetected": HTTPStatus(422),
    "error.chat.searchQueryEmpty": HTTPStatus(422),
    "error.chat.searchFailed": HTTPStatus(500),
    "error.chat.importInvalidFormat": HTTPStatus(422),
    "error.chat.importUnsupportedVersion": HTTPStatus(422),
    "error.chat.importFileTooLarge": HTTPStatus(413),
    "error.chat.importParseError": HTTPStatus(422),
    "error.chat.importDuplicateArchive": HTTPStatus(409),
    "error.chat.canonicalHistoryRequired": HTTPStatus(409),
    "error.chat.streamNotFound": HTTPStatus(404),
    "error.chat.streamStopFailed": HTTPStatus(500),
    "error.chat.exportJobActiveConflict": HTTPStatus(409),
    "error.chat.exportJobStateConflict": HTTPStatus(409),
    # Database errors
    "error.database.connectionError": HTTPStatus(500),
    "error.database.queryError": HTTPStatus(500),
    "error.database.constraintViolation": HTTPStatus(409),
    "error.database.uniqueConstraintViolation": HTTPStatus(409),
    "error.database.migrationPreconditionFailed": HTTPStatus(409),
    "error.database.migrationConfirmationRequired": HTTPStatus(400),
    "error.database.migrationLockUnavailable": HTTPStatus(409),
    "error.database.migrationAuthorityRequired": HTTPStatus(403),
    "error.database.installationIncomplete": HTTPStatus(503),
    # External API errors
    "error.externalApi.openaiError": HTTPStatus(502),
    "error.externalApi.openaiTimeout": HTTPStatus(504),
    "error.externalApi.openaiStreamInterrupted": HTTPStatus(502),
    "error.externalApi.openaiRateLimit": HTTPStatus(429),
    "error.externalApi.modelLoadError": HTTPStatus(502),
    "error.externalApi.modelUnloadError": HTTPStatus(502),
    # Provider errors
    "error.provider.notFound": HTTPStatus(404),
    "error.provider.noActiveProvider": HTTPStatus(500),
    "error.provider.ambiguousModelReference": HTTPStatus(422),
    "error.provider.modelNotFound": HTTPStatus(404),
    "error.provider.modelSelectionRequired": HTTPStatus(422),
    "error.provider.inactive": HTTPStatus(400),
    "error.provider.alreadyExists": HTTPStatus(400),
    "error.provider.reservedId": HTTPStatus(400),
    "error.provider.managementNotSupported": HTTPStatus(400),
    "error.provider.draftTestTimeout": HTTPStatus(504),
    "error.provider.draftTestUnsupported": HTTPStatus(400),
    "error.provider.draftTestUpstreamUnavailable": HTTPStatus(502),
    "error.provider.draftTestMalformedResponse": HTTPStatus(502),
    "error.provider.upstreamResponseInvalid": HTTPStatus(502),
    "error.provider.requestOptionsInvalid": HTTPStatus(422),
    # Validation errors
    "error.validation.fieldRequired": HTTPStatus(422),
    "error.validation.fieldInvalid": HTTPStatus(422),
    "error.validation.requestValidation": HTTPStatus(422),
    "error.validation.userAlreadyExists": HTTPStatus(409),
    "error.validation.emailAlreadyExists": HTTPStatus(409),
    "error.validation.passwordWeak": HTTPStatus(422),
    "error.validation.lastActiveAdminProtected": HTTPStatus(409),
    "error.validation.textContentTooLarge": HTTPStatus(413),
    "error.validation.modelAnnotationSourceNotFound": HTTPStatus(404),
    "error.validation.modelAnnotationDestinationNotFound": HTTPStatus(404),
    "error.validation.modelAnnotationConflict": HTTPStatus(409),
    # Server errors
    "error.server.internalError": HTTPStatus(500),
    "error.server.configurationError": HTTPStatus(500),
    "error.server.notFound": HTTPStatus(404),
    "error.server.methodNotAllowed": HTTPStatus(405),
    "error.server.modelLeaseControlRevisionConflict": HTTPStatus(409),
    "error.server.workflowRevisionConflict": HTTPStatus(409),
    "error.server.workflowPresetUpdateConflict": HTTPStatus(409),
    "error.server.runtimeContractVersionMismatch": HTTPStatus(409),
    # Media errors
    "error.media.unsupportedMimeType": HTTPStatus(422),
    "error.media.fileTooLarge": HTTPStatus(413),
    "error.media.tooManyFiles": HTTPStatus(422),
    "error.media.uploadNotFound": HTTPStatus(404),
    "error.media.storageError": HTTPStatus(500),
    "error.media.invalidPurpose": HTTPStatus(422),
    "error.media.payloadTooLarge": HTTPStatus(400),
    "error.media.mediaInUse": HTTPStatus(409),
    "error.media.transformBusy": HTTPStatus(429),
    "error.media.integrityError": HTTPStatus(409),
    # Setup errors
    "error.setup.claimRejected": HTTPStatus(403),
    "error.setup.installationAlreadyComplete": HTTPStatus(409),
    "error.setup.requestOriginRejected": HTTPStatus(403),
}


def get_http_status_code(error: AppException) -> int:
    """Get HTTP status code for an AppException.

    Args:
        error: The AppException to get status code for

    Returns:
        HTTP status code (defaults to 500 if not found)
    """
    return HTTP_STATUS_MAP.get(error.error_code.value, HTTPStatus(500))


class ErrorHandler:
    """Handles conversion of domain errors to HTTP responses."""

    @staticmethod
    def to_http_exception(
        error: AppException,
        *,
        occurrence_context: ErrorOccurrenceContext | None = None,
        debug: ErrorDebugDetails | None = None,
        status_code: int | None = None,
    ) -> HTTPException:
        """Convert domain error to HTTPException with appropriate status code."""
        resolved_context = occurrence_context or get_current_error_occurrence_context()
        error_response_data = ErrorResponseData.from_exception(
            error,
            occurrence_context=resolved_context,
            debug=debug,
        )

        return HTTPException(
            status_code=status_code if status_code is not None else get_http_status_code(error),
            detail=error_response_data.to_dict(),
            headers=getattr(error, "headers", None),
        )
