from collections.abc import Callable
from email.message import Message
from io import BytesIO
from urllib import error
from urllib.request import Request

import pytest

from filomesa.domain.errors.codes import AuthErrorCode, ExternalApiErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import (
    RUNTIME_CONTRACT_VERSION_HEADER,
)
from filomesa.presentation.cli import api_client as api_client_module
from filomesa.presentation.cli.api_client import APIClientConfig, HTTPCLIAPIClient
from filomesa.presentation.cli.auth_state import CLIAuthKind
from filomesa.presentation.schemas.responses.auth import LoginResponse


class StubHTTPCLIAPIClient(HTTPCLIAPIClient):
    """HTTPCLIAPIClient test double with injectable JSON payload."""

    def __init__(self, payload: dict[str, object]) -> None:
        super().__init__(APIClientConfig(server_url="http://127.0.0.1:8000"))
        self._payload = payload

    def request_json(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, object] | None = None,
        form_body: dict[str, str] | None = None,
        authenticated: bool = True,
    ) -> dict[str, object]:
        del method, path, json_body, form_body, authenticated
        return self._payload


class StubHTTPResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self) -> StubHTTPResponse:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        del exc_type, exc, tb

    def read(self) -> bytes:
        return self._body


class StubSSEResponse:
    def __init__(self, lines: list[bytes]) -> None:
        self._lines = lines

    def __enter__(self) -> StubSSEResponse:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        del exc_type, exc, tb

    def __iter__(self):
        return iter(self._lines)


class FailingSSEResponse(StubSSEResponse):
    def __iter__(self):
        yield self._lines[0]
        raise error.URLError("stream interrupted")


def _stub_urlopen_with_response(response: object) -> Callable[[Request, float], object]:
    def _urlopen(req: Request, timeout: float) -> object:
        del req, timeout
        return response

    return _urlopen


def _stub_urlopen_with_error(exc: Exception) -> Callable[[Request, float], object]:
    def _urlopen(req: Request, timeout: float) -> object:
        del req, timeout
        raise exc

    return _urlopen


def _build_http_error(code: int, payload: bytes) -> error.HTTPError:
    return error.HTTPError(
        url="http://127.0.0.1:8000/test",
        code=code,
        msg="HTTP error",
        hdrs=Message(),
        fp=BytesIO(payload),
    )


def test_request_model_validates_response_payload() -> None:
    """request_model should validate JSON responses with the provided schema."""
    client = StubHTTPCLIAPIClient(
        {
            "session_expires_at": "2026-01-01T00:00:00Z",
            "user": {
                "id": "11111111-1111-1111-1111-111111111111",
                "username": "admin",
                "email": "admin@example.com",
                "role": "admin",
                "is_active": True,
            },
        }
    )

    response = client.request_model("POST", "/auth/login", response_model=LoginResponse, authenticated=False)

    assert response.session_expires_at is not None
    assert response.user.username == "admin"


def test_request_model_raises_when_response_payload_is_invalid() -> None:
    """request_model should translate schema validation errors to AppException."""
    client = StubHTTPCLIAPIClient({"api_key": "lp_test_key"})

    try:
        client.request_model("POST", "/auth/login", response_model=LoginResponse, authenticated=False)
    except AppException as exc:
        assert exc.error_code == ValidationErrorCode.FIELD_INVALID
    else:
        raise AssertionError("AppException was not raised")


def test_build_http_error_uses_structured_error_response() -> None:
    """HTTP error payloads should preserve server error codes and detail messages."""
    payload = (
        '{"detail":{"detail":"Authentication required","error_id":"11111111-1111-4111-8111-111111111111",'
        '"error_code":"error.auth.tokenMissing",'
        '"category":"auth","workflow_error_policy":null,"context":null,'
        '"timestamp":"2026-03-26T00:00:00Z"}}'
    )

    error = HTTPCLIAPIClient._build_http_error(payload, 401)

    assert error.error_code == AuthErrorCode.TOKEN_MISSING
    assert error.message == "Authentication required"
    assert error.context["status_code"] == 401


def test_build_http_error_falls_back_for_plain_text_payload() -> None:
    """Non-JSON HTTP error payloads should fall back to an external API error."""
    error = HTTPCLIAPIClient._build_http_error("upstream failed", 502)

    assert error.error_code == ExternalApiErrorCode.OPENAI_ERROR
    assert error.message == "upstream failed"
    assert error.context["status_code"] == 502


def test_decode_json_object_response_raises_for_invalid_json() -> None:
    """Successful responses must still be valid JSON objects."""
    with pytest.raises(AppException) as exc_info:
        HTTPCLIAPIClient._decode_json_object_response("<html>oops</html>")

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_build_request_uses_api_key_as_bearer_token() -> None:
    """API key credentials should be sent in the Authorization header."""
    client = HTTPCLIAPIClient(
        APIClientConfig(
            server_url="http://127.0.0.1:8000",
            credential_type=CLIAuthKind.API_KEY,
            api_key="lp_test_key",
        )
    )

    request = client._build_request(
        method="GET", path="/api/users/me", json_body=None, form_body=None, authenticated=True
    )

    assert request.headers["Authorization"] == "Bearer lp_test_key"


def test_request_json_returns_empty_dict_for_empty_body(monkeypatch: pytest.MonkeyPatch) -> None:
    """Empty successful responses should decode to an empty dict."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))

    monkeypatch.setattr(api_client_module.request, "urlopen", _stub_urlopen_with_response(StubHTTPResponse(b"")))

    assert client.request_json("GET", "/status") == {}


def test_request_json_decodes_non_empty_body(monkeypatch: pytest.MonkeyPatch) -> None:
    """Successful JSON responses should be decoded to objects."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))

    monkeypatch.setattr(
        api_client_module.request,
        "urlopen",
        _stub_urlopen_with_response(StubHTTPResponse(b'{"status":"ok"}')),
    )

    assert client.request_json("GET", "/status") == {"status": "ok"}


def test_request_json_raises_app_exception_for_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """HTTP error responses should be translated to AppException."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))
    http_error = _build_http_error(401, b"plain error")

    monkeypatch.setattr(api_client_module.request, "urlopen", _stub_urlopen_with_error(http_error))

    with pytest.raises(AppException) as exc_info:
        client.request_json("GET", "/status")

    assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_ERROR
    assert exc_info.value.context["status_code"] == 401


def test_request_json_raises_timeout_for_url_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Network failures should map to timeout errors."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))
    url_error = error.URLError("connection refused")

    monkeypatch.setattr(api_client_module.request, "urlopen", _stub_urlopen_with_error(url_error))

    with pytest.raises(AppException) as exc_info:
        client.request_json("GET", "/status")

    assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_TIMEOUT


def test_request_sse_yields_messages(monkeypatch: pytest.MonkeyPatch) -> None:
    """SSE requests should stream data lines as message payloads."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))
    response = StubSSEResponse([b"data: first\n", b"\n", b"data: second\n", b"data: line\n", b"\n"])

    monkeypatch.setattr(api_client_module.request, "urlopen", _stub_urlopen_with_response(response))

    messages = list(client.request_sse("POST", "/chat"))

    assert messages == ["first", "second\nline"]


def test_request_sse_translates_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """SSE HTTP failures should also be translated to AppException."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))
    http_error = _build_http_error(502, b"upstream failed")

    monkeypatch.setattr(api_client_module.request, "urlopen", _stub_urlopen_with_error(http_error))

    with pytest.raises(AppException) as exc_info:
        list(client.request_sse("POST", "/chat"))

    assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_ERROR
    assert exc_info.value.context["status_code"] == 502


def test_request_sse_translates_url_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """SSE network failures should map to timeout errors."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))

    monkeypatch.setattr(api_client_module.request, "urlopen", _stub_urlopen_with_error(error.URLError("timeout")))

    with pytest.raises(AppException) as exc_info:
        list(client.request_sse("POST", "/chat"))

    assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_TIMEOUT


def test_iter_sse_messages_reraises_app_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))
    app_error = AppException(ValidationErrorCode.FIELD_INVALID, "bad event")

    def _raise_app_error(response: object) -> object:
        del response
        raise app_error

    monkeypatch.setattr(api_client_module, "iter_sse_messages", _raise_app_error)

    with pytest.raises(AppException) as exc_info:
        list(client._iter_sse_messages(object()))

    assert exc_info.value is app_error


def test_iter_sse_messages_translates_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))
    http_error = _build_http_error(502, b"upstream failed")

    def _raise_http_error(response: object) -> object:
        del response
        raise http_error

    monkeypatch.setattr(api_client_module, "iter_sse_messages", _raise_http_error)

    with pytest.raises(AppException) as exc_info:
        list(client._iter_sse_messages(object()))

    assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_ERROR


def test_iter_sse_messages_translates_os_error(monkeypatch: pytest.MonkeyPatch) -> None:
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))

    def _raise_os_error(response: object) -> object:
        del response
        raise OSError("boom")

    monkeypatch.setattr(api_client_module, "iter_sse_messages", _raise_os_error)

    with pytest.raises(AppException) as exc_info:
        list(client._iter_sse_messages(object()))

    assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_TIMEOUT


def test_request_sse_translates_url_error_during_iteration(monkeypatch: pytest.MonkeyPatch) -> None:
    """SSE failures after the response opens should still map to AppException."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))
    response = FailingSSEResponse([b"data: first\n", b"\n"])

    monkeypatch.setattr(api_client_module.request, "urlopen", _stub_urlopen_with_response(response))

    with pytest.raises(AppException) as exc_info:
        list(client.request_sse("POST", "/chat"))

    assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_TIMEOUT


def test_build_request_raises_when_authentication_is_required_without_credentials() -> None:
    """Authenticated requests should fail when no credential is configured."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000"))

    with pytest.raises(AppException) as exc_info:
        client._build_request(method="GET", path="/api/users/me", json_body=None, form_body=None, authenticated=True)

    assert exc_info.value.error_code == AuthErrorCode.TOKEN_MISSING


def test_build_request_rejects_json_and_form_payload_together() -> None:
    """JSON and form bodies are mutually exclusive."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))

    with pytest.raises(AppException) as exc_info:
        client._build_request(
            method="POST",
            path="/auth/login",
            json_body={"username": "admin"},
            form_body={"password": "secret"},
            authenticated=True,
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_build_request_encodes_json_body() -> None:
    """JSON payloads should be serialized with the proper content type."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))

    request = client._build_request(
        method="POST",
        path="/chat",
        json_body={"message": "hello"},
        form_body=None,
        authenticated=True,
    )

    assert request.headers["Content-type"] == "application/json"
    assert dict(request.header_items())[RUNTIME_CONTRACT_VERSION_HEADER.capitalize()] == "1"
    assert request.data == b'{"message": "hello"}'


def test_build_request_encodes_form_body() -> None:
    """Form payloads should be URL encoded."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))

    request = client._build_request(
        method="POST",
        path="/auth/login",
        json_body=None,
        form_body={"username": "admin", "password": "secret"},
        authenticated=True,
    )

    assert request.headers["Content-type"] == "application/x-www-form-urlencoded"
    assert request.data == b"username=admin&password=secret"


def test_build_request_uses_api_key_by_default() -> None:
    """API keys should be used as the CLI bearer credential."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000", api_key="lp_test_key"))

    request = client._build_request(
        method="GET", path="/api/users/me", json_body=None, form_body=None, authenticated=True
    )

    assert request.headers["Authorization"] == "Bearer lp_test_key"


def test_resolve_auth_value_returns_none_for_unknown_credential_type() -> None:
    """_resolve_auth_value should return None for unrecognised credential types."""
    config = APIClientConfig.__new__(APIClientConfig)
    object.__setattr__(config, "server_url", "http://127.0.0.1:8000")
    object.__setattr__(config, "credential_type", "unknown_future_kind")
    object.__setattr__(config, "api_key", None)
    object.__setattr__(config, "timeout_seconds", 30.0)
    client = HTTPCLIAPIClient(config)

    result = client._resolve_auth_value()

    assert result is None


def test_build_request_skips_authorization_for_unauthenticated_requests() -> None:
    """Unauthenticated requests should not add Authorization header."""
    client = HTTPCLIAPIClient(APIClientConfig(server_url="http://127.0.0.1:8000"))

    request = client._build_request(method="GET", path="/status", json_body=None, form_body=None, authenticated=False)

    assert "Authorization" not in request.headers


def test_decode_json_object_response_accepts_object_payload() -> None:
    """Object payloads should be returned unchanged."""
    assert HTTPCLIAPIClient._decode_json_object_response('{"ok":true}') == {"ok": True}


def test_decode_json_object_response_rejects_non_object_payload() -> None:
    """Successful responses must decode to JSON objects."""
    with pytest.raises(AppException) as exc_info:
        HTTPCLIAPIClient._decode_json_object_response('["not", "an", "object"]')

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_build_http_error_supports_direct_error_response_payload() -> None:
    """Raw ErrorResponse payloads should be preserved without envelope wrapping."""
    payload = (
        '{"detail":"Invalid request","error_id":"11111111-1111-4111-8111-111111111111",'
        '"error_code":"error.validation.fieldInvalid",'
        '"category":"validation","workflow_error_policy":null,"context":{"field":"username"},'
        '"timestamp":"2026-03-26T00:00:00Z"}'
    )

    client_error = HTTPCLIAPIClient._build_http_error(payload, 422)

    assert client_error.error_code == ValidationErrorCode.FIELD_INVALID
    assert client_error.message == "Invalid request"
    assert client_error.context == {"status_code": 422, "field": "username"}


def test_build_http_error_falls_back_for_non_object_json_payload() -> None:
    """Non-object JSON payloads should fall back to a generic upstream error."""
    client_error = HTTPCLIAPIClient._build_http_error('["bad"]', 500)

    assert client_error.error_code == ExternalApiErrorCode.OPENAI_ERROR
    assert client_error.message == '["bad"]'


def test_build_http_error_uses_envelope_string_detail() -> None:
    """String detail payloads should surface the embedded detail message."""
    payload = '{"detail":"Gateway unavailable"}'

    client_error = HTTPCLIAPIClient._build_http_error(payload, 503)

    assert client_error.error_code == ExternalApiErrorCode.OPENAI_ERROR
    assert client_error.message == "Gateway unavailable"
    assert client_error.context["status_code"] == 503


def test_build_http_error_falls_back_for_unrecognized_envelope() -> None:
    """Malformed envelope payloads should fall back to the raw payload."""
    payload = '{"detail": null, "error_code": "not-a-known-code"}'

    client_error = HTTPCLIAPIClient._build_http_error(payload, 500)

    assert client_error.error_code == ExternalApiErrorCode.OPENAI_ERROR
    assert client_error.message == payload
    assert client_error.context["status_code"] == 500


def test_build_http_error_falls_back_when_envelope_detail_is_none() -> None:
    """Envelope payloads with null detail should use the raw payload."""
    payload = '{"detail":null}'

    client_error = HTTPCLIAPIClient._build_http_error(payload, 401)

    assert client_error.error_code == ExternalApiErrorCode.OPENAI_ERROR
    assert client_error.message == payload
