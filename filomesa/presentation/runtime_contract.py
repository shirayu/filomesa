"""Public runtime version fence and checked-in endpoint inventory."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import (
    RUNTIME_CONTRACT_VERSION_HEADER,
    DurableActionKind,
    RuntimeEndpointId,
    runtime_contract_version_header_value,
)
from filomesa.infrastructure.error_context import get_or_create_error_runtime_context
from filomesa.infrastructure.error_handlers import ErrorHandler
from filomesa.presentation.route_matcher import build_template_matcher, matcher_matches_path


class RuntimeMethod(StrEnum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"


class RuntimeCapability(StrEnum):
    READ = "read"
    WRITE = "runtime-write"


class RuntimeOperation(StrEnum):
    SAVE = "save"
    IMPORT = "import"
    REPLACE = "replace"
    TITLE = "title"
    NONE = "none"
    ACTION_KIND_SEND = "action_kind=send"
    ACTION_KIND_EDIT_SUBMIT = "action_kind=edit-submit"
    ACTION_KIND_RESEND = "action_kind=resend"
    ACTION_KIND_REGENERATE = "action_kind=regenerate"
    FIXED_CONTINUE = "fixed=continue"
    ACTION_ID = "action_id"
    EXPORT_JOB_CREATE = "export-job-create"
    EXPORT_JOB_LIST = "export-job-list"
    EXPORT_JOB_CANCEL = "export-job-cancel"
    EXPORT_JOB_DELETE = "export-job-delete"


class RuntimeEndpointContract(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    endpoint_id: RuntimeEndpointId
    method: RuntimeMethod
    path_template: str
    operation: RuntimeOperation
    capability: RuntimeCapability
    provider_effect: bool


def _endpoint(
    endpoint_id: RuntimeEndpointId,
    method: RuntimeMethod,
    path: str,
    operation: RuntimeOperation,
    capability: RuntimeCapability,
    *,
    provider_effect: bool = False,
) -> RuntimeEndpointContract:
    return RuntimeEndpointContract(
        endpoint_id=endpoint_id,
        method=method,
        path_template=path,
        operation=operation,
        capability=capability,
        provider_effect=provider_effect,
    )


RUNTIME_ENDPOINT_INVENTORY = (
    _endpoint(
        RuntimeEndpointId.EXPORT_JOB_STATUS,
        RuntimeMethod.GET,
        "/api/exports/{job_id}",
        RuntimeOperation.EXPORT_JOB_CREATE,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.EXPORT_JOB_LIST,
        RuntimeMethod.GET,
        "/api/exports",
        RuntimeOperation.EXPORT_JOB_LIST,
        RuntimeCapability.READ,
    ),
    _endpoint(
        RuntimeEndpointId.EXPORT_JOB_CREATE,
        RuntimeMethod.POST,
        "/api/exports",
        RuntimeOperation.EXPORT_JOB_CREATE,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.EXPORT_JOB_CANCEL,
        RuntimeMethod.POST,
        "/api/exports/{job_id}/cancel",
        RuntimeOperation.EXPORT_JOB_CANCEL,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.EXPORT_JOB_DELETE,
        RuntimeMethod.DELETE,
        "/api/exports/{job_id}",
        RuntimeOperation.EXPORT_JOB_DELETE,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.ADMIN_USER_DELETE,
        RuntimeMethod.DELETE,
        "/api/admin/users/{user_id}",
        RuntimeOperation.NONE,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.SESSION_CREATE,
        RuntimeMethod.POST,
        "/api/sessions",
        RuntimeOperation.SAVE,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.SESSION_IMPORT,
        RuntimeMethod.POST,
        "/api/sessions/import",
        RuntimeOperation.IMPORT,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.SESSION_IMPORT_ZIP,
        RuntimeMethod.POST,
        "/api/sessions/import/zip",
        RuntimeOperation.IMPORT,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.SESSION_IMPORT_ZIP_TEMPORARY,
        RuntimeMethod.POST,
        "/api/sessions/import/zip/temporary",
        RuntimeOperation.IMPORT,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.SESSION_REPLACE,
        RuntimeMethod.PUT,
        "/api/sessions/{session_id}",
        RuntimeOperation.REPLACE,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.SESSION_TITLE,
        RuntimeMethod.PATCH,
        "/api/sessions/{session_id}",
        RuntimeOperation.TITLE,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.SESSION_DELETE,
        RuntimeMethod.DELETE,
        "/api/sessions/{session_id}",
        RuntimeOperation.NONE,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.MESSAGE_DELETE,
        RuntimeMethod.DELETE,
        "/api/sessions/{session_id}/messages/{message_id:uuid}",
        RuntimeOperation.NONE,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.BRANCH_DELETE,
        RuntimeMethod.DELETE,
        "/api/sessions/{session_id}/messages/branches",
        RuntimeOperation.NONE,
        RuntimeCapability.WRITE,
    ),
    *(
        _endpoint(
            RuntimeEndpointId.STREAM_OPEN,
            RuntimeMethod.POST,
            "/api/sessions/{session_id}/messages",
            RuntimeOperation(f"action_kind={kind.value}"),
            RuntimeCapability.WRITE,
            provider_effect=True,
        )
        for kind in (
            DurableActionKind.SEND,
            DurableActionKind.EDIT_SUBMIT,
            DurableActionKind.RESEND,
            DurableActionKind.REGENERATE,
        )
    ),
    _endpoint(
        RuntimeEndpointId.STREAM_CONTINUE,
        RuntimeMethod.POST,
        "/api/sessions/{session_id}/messages/{message_id}/continue",
        RuntimeOperation.FIXED_CONTINUE,
        RuntimeCapability.WRITE,
        provider_effect=True,
    ),
    _endpoint(
        RuntimeEndpointId.STREAM_STOP,
        RuntimeMethod.POST,
        "/api/sessions/{session_id}/messages/{message_id}/stop",
        RuntimeOperation.ACTION_ID,
        RuntimeCapability.WRITE,
    ),
    _endpoint(
        RuntimeEndpointId.RUNTIME_HISTORY,
        RuntimeMethod.GET,
        "/api/sessions/{session_id}/runtime/history",
        RuntimeOperation.NONE,
        RuntimeCapability.READ,
    ),
    _endpoint(
        RuntimeEndpointId.RUNTIME_HISTORY_PROBE,
        RuntimeMethod.GET,
        "/api/sessions/{session_id}/runtime/history/probe",
        RuntimeOperation.NONE,
        RuntimeCapability.READ,
    ),
    _endpoint(
        RuntimeEndpointId.WORKFLOW_EXECUTION_APPEND,
        RuntimeMethod.POST,
        "/api/workflows/executions",
        RuntimeOperation.NONE,
        RuntimeCapability.WRITE,
    ),
)


_FENCED_ROUTES = frozenset(
    (item.method.value, build_template_matcher(item.path_template)) for item in RUNTIME_ENDPOINT_INVENTORY
)


def is_version_fenced_request(method: str, path: str) -> bool:
    return any(
        method == expected_method and matcher_matches_path(matcher, path) for expected_method, matcher in _FENCED_ROUTES
    )


class RuntimeContractVersionMiddleware:
    """Reject inventory requests before dependency and body evaluation."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not is_version_fenced_request(scope["method"], scope["path"]):
            await self._app(scope, receive, send)
            return
        header_value = _header_value(scope, RUNTIME_CONTRACT_VERSION_HEADER.lower().encode("ascii"))
        if header_value == runtime_contract_version_header_value():
            await self._app(scope, receive, send)
            return
        error = AppException(ServerErrorCode.RUNTIME_CONTRACT_VERSION_MISMATCH)
        request = Request(scope, receive)
        runtime_context = get_or_create_error_runtime_context(request)
        http_exception = ErrorHandler.to_http_exception(
            error,
            occurrence_context=runtime_context.occurrence,
            status_code=409,
        )
        response = JSONResponse(
            status_code=http_exception.status_code,
            content=http_exception.detail,
            headers=http_exception.headers,
        )
        await response(scope, receive, send)


def _header_value(scope: Scope, header_name: bytes) -> str | None:
    for name, value in scope["headers"]:
        if name.lower() == header_name:
            return value.decode("ascii", errors="replace")
    return None
