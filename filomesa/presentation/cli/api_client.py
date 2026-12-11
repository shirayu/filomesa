import json
from collections.abc import Iterator
from typing import Any
from urllib import error, parse, request

from pydantic import ValidationError

from filomesa.domain.errors.codes import AuthErrorCode, ExternalApiErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import (
    RUNTIME_CONTRACT_VERSION_HEADER,
    runtime_contract_version_header_value,
)
from filomesa.presentation.cli.api_client_errors import build_http_error, decode_json_object_response
from filomesa.presentation.cli.api_client_types import (
    APIClientConfig,
    CLIAPIClientInterface,
    ErrorEnvelope,
    ResponseModelT,
)
from filomesa.presentation.cli.auth_state import CLIAuthKind
from filomesa.presentation.cli.sse import iter_sse_messages

__all__ = [
    "APIClientConfig",
    "CLIAPIClientInterface",
    "ErrorEnvelope",
    "HTTPCLIAPIClient",
    "ResponseModelT",
]


class HTTPCLIAPIClient:
    """Minimal HTTP API client shared by CLI commands."""

    def __init__(self, config: APIClientConfig) -> None:
        self._config = config

    def request_json(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        form_body: dict[str, str] | None = None,
        authenticated: bool = True,
    ) -> dict[str, Any]:
        """Execute an HTTP request and decode a JSON object response."""
        req = self._build_request(
            method=method,
            path=path,
            json_body=json_body,
            form_body=form_body,
            authenticated=authenticated,
        )
        try:
            with request.urlopen(req, timeout=self._config.timeout_seconds) as response:
                raw_body = response.read().decode("utf-8")
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8")
            raise self._build_http_error(detail, exc.code) from exc
        except error.URLError as exc:
            raise AppException(
                ExternalApiErrorCode.OPENAI_TIMEOUT,
                message=str(exc.reason),
            ) from exc

        if not raw_body:
            return {}

        return self._decode_json_object_response(raw_body)

    def request_model(
        self,
        method: str,
        path: str,
        *,
        response_model: type[ResponseModelT],
        json_body: dict[str, Any] | None = None,
        form_body: dict[str, str] | None = None,
        authenticated: bool = True,
    ) -> ResponseModelT:
        """Execute an HTTP request and decode a Pydantic response model."""
        payload = self.request_json(
            method,
            path,
            json_body=json_body,
            form_body=form_body,
            authenticated=authenticated,
        )
        try:
            return response_model.model_validate(payload)
        except ValidationError as exc:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                message=f"Invalid response payload for {response_model.__name__}",
            ) from exc

    def request_sse(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        form_body: dict[str, str] | None = None,
        authenticated: bool = True,
    ) -> Iterator[str]:
        """Execute an HTTP request and yield SSE data payloads."""
        req = self._build_request(
            method=method,
            path=path,
            json_body=json_body,
            form_body=form_body,
            authenticated=authenticated,
        )
        req.add_header("Accept", "text/event-stream")

        try:
            response = request.urlopen(req, timeout=self._config.timeout_seconds)
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8")
            raise self._build_http_error(detail, exc.code) from exc
        except error.URLError as exc:
            raise AppException(
                ExternalApiErrorCode.OPENAI_TIMEOUT,
                message=str(exc.reason),
            ) from exc

        return self._iter_sse_messages(response)

    def _iter_sse_messages(self, response: Any) -> Iterator[str]:
        """Iterate SSE events and normalize transport errors to AppException."""
        try:
            yield from iter_sse_messages(response)
        except AppException:
            raise
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8")
            raise self._build_http_error(detail, exc.code) from exc
        except error.URLError as exc:
            raise AppException(
                ExternalApiErrorCode.OPENAI_TIMEOUT,
                message=str(exc.reason),
            ) from exc
        except (OSError, TimeoutError) as exc:
            raise AppException(
                ExternalApiErrorCode.OPENAI_TIMEOUT,
                message=str(exc),
            ) from exc

    def _build_request(
        self,
        *,
        method: str,
        path: str,
        json_body: dict[str, Any] | None,
        form_body: dict[str, str] | None,
        authenticated: bool,
    ) -> request.Request:
        headers = {
            "Accept": "application/json",
            RUNTIME_CONTRACT_VERSION_HEADER: runtime_contract_version_header_value(),
        }
        data: bytes | None = None

        if authenticated:
            auth_value = self._resolve_auth_value()
            if auth_value is None:
                raise AppException(AuthErrorCode.TOKEN_MISSING, message="Authentication required")
            headers["Authorization"] = f"Bearer {auth_value}"

        if json_body is not None and form_body is not None:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                message="json_body and form_body cannot be used together",
            )

        if json_body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(json_body).encode("utf-8")
        elif form_body is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            data = parse.urlencode(form_body).encode("utf-8")

        return request.Request(
            url=f"{self._config.server_url.rstrip('/')}/{path.lstrip('/')}",
            data=data,
            headers=headers,
            method=method.upper(),
        )

    def _resolve_auth_value(self) -> str | None:
        """Resolve the configured credential value."""
        if self._config.credential_type == CLIAuthKind.API_KEY or self._config.credential_type is None:
            return self._config.api_key
        return None

    @staticmethod
    def _decode_json_object_response(raw_body: str) -> dict[str, Any]:
        return decode_json_object_response(raw_body)

    @staticmethod
    def _build_http_error(payload: str, status_code: int) -> AppException:
        return build_http_error(payload, status_code)
