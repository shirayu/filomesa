"""Deterministic OpenAI-compatible provider for E2E tests."""

from __future__ import annotations

import json
import re
import socket
import threading
import time
from collections.abc import Generator
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, TypeGuard
from urllib.parse import urlparse

import requests

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.value_objects.identifiers import DurationSeconds, ProviderId, ProviderModelId, WireModelId
from filomesa.presentation.constants import AuthCookieName, AuthHeaderName
from tests.e2e.login_admission_helpers import post_login_with_retry
from tests.e2e.openai_mock_provider_scripts import CompletionGateRegistry, ScriptDisconnect, ScriptGate, ScriptStep

PROVIDER_READINESS_TIMEOUT_SECONDS: DurationSeconds = 5
PROVIDER_READINESS_REQUEST_TIMEOUT_SECONDS: DurationSeconds = 1
PROVIDER_READINESS_POLL_INTERVAL_SECONDS: DurationSeconds = 1


def _validate_server_address(value: object) -> tuple[str, int]:
    if not _is_two_part_tuple(value):
        raise TypeError("test server did not expose a host/port address")
    host, port = value
    if not isinstance(host, str) or not host:
        raise TypeError("test server exposed an invalid host")
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65_535:
        raise TypeError("test server exposed an invalid port")
    return host, port


def _is_two_part_tuple(value: object) -> TypeGuard[tuple[object, object]]:
    return isinstance(value, tuple) and len(value) == 2  # pyright: ignore[reportUnknownArgumentType] - socket address API is untyped


def _is_message_list(value: object) -> TypeGuard[list[Any]]:
    return isinstance(value, list)


class E2EOpenAIProvider:
    """Small OpenAI-compatible provider used by chat persistence E2E tests."""

    provider_model_id: ProviderModelId = "mock"

    def __init__(self, provider_id: ProviderId = "e2e", *, model_management: bool = False) -> None:
        self.provider_id = provider_id
        self._model_management = model_management
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._make_handler())
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._scripts: dict[str, list[ScriptStep]] = {}
        self._completion_gates = CompletionGateRegistry()
        self._started = False
        self._stopped = False

    @property
    def base_url(self) -> str:
        host, port = _validate_server_address(self._server.server_address)
        return f"http://{host}:{port}/v1"

    @property
    def model_management_url(self) -> str | None:
        """Return the optional model-management endpoint exposed by this mock."""
        if not self._model_management:
            return None
        host, port = _validate_server_address(self._server.server_address)
        return f"http://{host}:{port}"

    @property
    def wire_model_id(self) -> WireModelId:
        return f"{self.provider_id}/{self.provider_model_id}"

    def start(self) -> None:
        if self._started:
            return
        self._thread.start()
        self._started = True
        try:
            self._wait_for_readiness()
        except BaseException:
            self.stop()
            raise

    def _wait_for_readiness(self) -> None:
        """Wait until the mock accepts requests on its model-list endpoint."""
        deadline = time.monotonic() + PROVIDER_READINESS_TIMEOUT_SECONDS
        last_error: requests.RequestException | None = None

        while time.monotonic() < deadline:
            try:
                with requests.get(
                    f"{self.base_url}/models", timeout=PROVIDER_READINESS_REQUEST_TIMEOUT_SECONDS
                ) as response:
                    response.raise_for_status()
            except requests.RequestException as error:
                last_error = error
            else:
                return
            time.sleep(PROVIDER_READINESS_POLL_INTERVAL_SECONDS)

        raise RuntimeError(
            f"E2E OpenAI provider did not become ready within "
            f"{PROVIDER_READINESS_TIMEOUT_SECONDS}s: {self.diagnostic()} "
            f"last_error={last_error}"
        ) from last_error

    def stop(self) -> None:
        if self._stopped:
            return
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)
        self._stopped = True

    def diagnostic(self) -> str:
        """Return bounded provider state for a failure artifact."""
        return (
            f"provider_id={self.provider_id} server_alive={self._thread.is_alive()} "
            f"script_count={len(self._scripts)} registered_lifecycle={self._started and not self._stopped}"
        )

    def clear_scripts(self) -> None:
        """Remove test scripts so a session-scoped provider cannot leak state across tests."""
        self._scripts.clear()

    def set_script(
        self,
        key: str,
        chunks: list[str | float | ScriptGate | ScriptDisconnect],
        delay_seconds: float = 0.0,
    ) -> None:
        """Register the stream script served when ``key`` appears in the request.

        Steps are served in order: strings become content chunks, ``ScriptGate``
        entries block until the test releases them, and ``delay_seconds`` (when
        positive) is inserted after every chunk.
        """
        steps: list[ScriptStep] = []
        for chunk in chunks:
            steps.append(chunk)
            if isinstance(chunk, str) and delay_seconds > 0:
                steps.append(delay_seconds)
        self._scripts[key] = steps

    def set_completion_gate(self, key: str, gate: ScriptGate) -> None:
        """Pause a non-streaming completion whose request contains ``key``."""
        self._completion_gates.set(key, gate)

    def set_next_completion_gate(self, gate: ScriptGate) -> None:
        """Pause the next non-streaming completion request."""
        self._completion_gates.set_next(gate)

    def _take_completion_gate(self, body: dict[str, Any]) -> ScriptGate | None:
        return self._completion_gates.take(body)

    def _select_script(self, body: dict[str, Any]) -> list[ScriptStep]:
        messages_value = body.get("messages", [])
        if not _is_message_list(messages_value):
            return ["E2E mock response."]
        messages = messages_value
        registered_scripts = list(self._scripts.items())
        for message in reversed(messages):
            message_text = json.dumps(message, ensure_ascii=False, sort_keys=True)
            matching_scripts = [
                (len(key), registration_index, steps)
                for registration_index, (key, steps) in enumerate(registered_scripts)
                if key in message_text
            ]
            if matching_scripts:
                _, _, steps = max(matching_scripts, key=lambda match: (match[0], match[1]))
                return steps
        return ["E2E mock response."]

    def _make_handler(self) -> type[BaseHTTPRequestHandler]:
        provider = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *_args: Any) -> None:
                del format, _args
                return

            def do_GET(self) -> None:
                path = urlparse(self.path).path
                if path == "/v1/models":
                    self._send_json(
                        {
                            "object": "list",
                            "data": [
                                {
                                    "id": provider.provider_model_id,
                                    "object": "model",
                                    "created": 0,
                                    "owned_by": "e2e",
                                    "context_length": 4096,
                                    "architecture": {
                                        "input_modalities": [],
                                        "output_modalities": [],
                                    },
                                }
                            ],
                        }
                    )
                    return
                if provider._model_management and path == "/api/events":
                    status_data = json.dumps([{"id": provider.provider_model_id, "state": "ready"}])
                    event = json.dumps({"type": "modelStatus", "data": status_data})
                    encoded = f"data: {event}\n\n".encode()
                    self.send_response(HTTPStatus.OK)
                    self.send_header("content-type", "text/event-stream")
                    self.send_header("cache-control", "no-cache")
                    self.send_header("connection", "close")
                    self.send_header("content-length", str(len(encoded)))
                    self.end_headers()
                    self.wfile.write(encoded)
                    return
                if provider._model_management and path == f"/upstream/{provider.provider_model_id}/":
                    self._send_json({"status": "ready"})
                    return
                self.send_error(HTTPStatus.NOT_FOUND)

            def do_POST(self) -> None:
                path = urlparse(self.path).path
                if provider._model_management and path == f"/api/models/unload/{provider.provider_model_id}":
                    self._send_json({"status": "unloaded"})
                    return
                if path != "/v1/chat/completions":
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return

                length = int(self.headers.get("content-length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                if body.get("stream") is True:
                    self._send_stream(provider._select_script(body))
                    return
                if (completion_gate := provider._take_completion_gate(body)) is not None:
                    completion_gate.wait_for_release()
                self._send_json(
                    {
                        "id": "e2e-chat-completion",
                        "object": "chat.completion",
                        "created": 0,
                        "model": provider.provider_model_id,
                        "choices": [
                            {
                                "index": 0,
                                "message": {"role": "assistant", "content": "E2E mock response."},
                                "finish_reason": "stop",
                            }
                        ],
                    }
                )

            def _send_json(self, payload: dict[str, Any]) -> None:
                encoded = json.dumps(payload).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

            def _send_stream(self, steps: list[ScriptStep]) -> None:
                self.send_response(HTTPStatus.OK)
                self.send_header("content-type", "text/event-stream")
                self.send_header("cache-control", "no-cache")
                self.send_header("connection", "close")
                if any(isinstance(step, ScriptDisconnect) for step in steps):
                    # A close-delimited EOF is successful HTTP. Declare an unfinished
                    # body so httpx reports a transport failure after the flushed chunks.
                    self.send_header("content-length", "1048576")
                self.end_headers()
                chunk_index = 0
                for step in steps:
                    if isinstance(step, ScriptDisconnect):
                        try:
                            self.connection.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                        self.connection.close()
                        return
                    if isinstance(step, ScriptGate):
                        if not step.wait_for_release():
                            return  # Safety timeout elapsed: abandon the stream without [DONE].
                        continue
                    if isinstance(step, float):
                        time.sleep(step)
                        continue
                    if not self._write_stream_payload(
                        {
                            "id": f"e2e-chatcmpl-{chunk_index}",
                            "object": "chat.completion.chunk",
                            "created": 0,
                            "model": provider.provider_model_id,
                            "choices": [{"index": 0, "delta": {"content": step}, "finish_reason": None}],
                        }
                    ):
                        return
                    chunk_index += 1
                if not self._write_stream_payload(
                    {
                        "id": "e2e-chatcmpl-final",
                        "object": "chat.completion.chunk",
                        "created": 0,
                        "model": provider.provider_model_id,
                        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                    }
                ):
                    return
                self._write_stream_data("data: [DONE]\n\n")

            def _write_stream_payload(self, payload: dict[str, Any]) -> bool:
                return self._write_stream_data(f"data: {json.dumps(payload)}\n\n")

            def _write_stream_data(self, data: str) -> bool:
                try:
                    self.wfile.write(data.encode("utf-8"))
                    self.wfile.flush()
                except BrokenPipeError, ConnectionResetError:
                    # The client already closed the stream (typically the backend
                    # aborting the upstream read after Stop); the script ends here.
                    return False
                return True

        return Handler


def run_e2e_openai_provider(provider_id: ProviderId = "e2e") -> Generator[E2EOpenAIProvider]:
    provider = E2EOpenAIProvider(provider_id=provider_id)
    provider.start()
    try:
        yield provider
    finally:
        provider.stop()


class E2EProviderRegistration:
    """Receipt proving that a provider registration was acquired."""

    def __init__(
        self,
        provider: E2EOpenAIProvider,
        session: requests.Session,
        headers: dict[str, str],
    ) -> None:
        self.provider = provider
        self.session = session
        self.headers = headers
        self.registered = True
        self.deleted = False

    def mark_deleted(self) -> None:
        self.deleted = True

    def diagnostic(self) -> str:
        return (
            f"provider_registration={self.provider.provider_id} registered={str(self.registered).lower()} "
            f"deleted={str(self.deleted).lower()}"
        )


def _provider_payload(provider: E2EOpenAIProvider) -> dict[str, Any]:
    return {
        "id": provider.provider_id,
        "name": "E2E OpenAI Mock",
        "provider_type": "openai_compatible",
        "base_url": provider.base_url,
        "api_key": "e2e",
        "timeout_seconds": 30,
        "model_management_url": getattr(provider, "model_management_url", None),
        "stream_first_token_timeout_seconds": 5,
        "stream_inter_chunk_timeout_seconds": SystemConfigDefaults.LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT,
        "is_active": True,
    }


def _login_admin(base_url: str, admin_credentials: dict[str, str]) -> tuple[requests.Session, dict[str, str]]:
    session = requests.Session()
    session.headers["Origin"] = base_url
    response = post_login_with_retry(
        lambda: session.post(
            f"{base_url}/auth/login",
            data={"username": admin_credentials["username"], "password": admin_credentials["password"]},
            timeout=10,
        ),
        status_code=lambda response: response.status_code,
        response_headers=lambda response: response.headers,
    )
    response.raise_for_status()
    csrf_token = session.cookies.get(AuthCookieName.CSRF_TOKEN.value)
    assert csrf_token is not None
    return session, {AuthHeaderName.CSRF_TOKEN.value: csrf_token}


def register_e2e_openai_provider(
    *,
    base_url: str,
    admin_credentials: dict[str, str],
    provider: E2EOpenAIProvider,
) -> E2EProviderRegistration:
    """Acquire provider registration ownership before smoke verification."""
    session, headers = _login_admin(base_url, admin_credentials)
    payload = _provider_payload(provider)
    provider_id = provider.provider_id
    create_response = session.post(f"{base_url}/api/admin/providers", json=payload, headers=headers, timeout=10)
    if create_response.status_code == HTTPStatus.BAD_REQUEST:
        update_payload = dict(payload)
        update_response = session.put(
            f"{base_url}/api/admin/providers/{provider_id}",
            json=update_payload,
            headers=headers,
            timeout=10,
        )
        update_response.raise_for_status()
    else:
        create_response.raise_for_status()
    return E2EProviderRegistration(provider, session, headers)


def smoke_test_e2e_openai_provider(
    *,
    base_url: str,
    admin_credentials: dict[str, str],
    provider: E2EOpenAIProvider,
    registration: E2EProviderRegistration,
) -> None:
    for attempt in range(5):
        with registration.session.post(
            f"{base_url}/api/chat/completions",
            json={
                "model": provider.wire_model_id,
                "messages": [{"role": "user", "content": "e2e provider smoke"}],
                "stream": True,
            },
            headers=registration.headers,
            stream=True,
            timeout=10,
        ) as smoke_response:
            if smoke_response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR and attempt < 4:
                time.sleep(0.2)  # lint: allow-real-sleep - backend setup retry window
                continue
            smoke_response.raise_for_status()
            first_line = next(smoke_response.iter_lines(), b"")
            assert first_line.startswith(b"data: "), first_line
        return


def configure_e2e_openai_provider(
    *,
    base_url: str,
    admin_credentials: dict[str, str],
    provider: E2EOpenAIProvider,
) -> E2EProviderRegistration:
    """Register and smoke-test a provider, returning its registration receipt."""
    registration = register_e2e_openai_provider(
        base_url=base_url,
        admin_credentials=admin_credentials,
        provider=provider,
    )
    smoke_test_e2e_openai_provider(
        base_url=base_url,
        admin_credentials=admin_credentials,
        provider=provider,
        registration=registration,
    )
    return registration


def delete_e2e_openai_provider_config(
    *,
    base_url: str,
    admin_credentials: dict[str, str],
    registration: E2EProviderRegistration,
) -> None:
    """Delete a temporary provider registration and record the cleanup receipt."""
    session, headers = _login_admin(base_url, admin_credentials)
    response = session.delete(
        f"{base_url}/api/admin/providers/{registration.provider.provider_id}",
        headers=headers,
        timeout=10,
    )
    if response.status_code not in (HTTPStatus.NO_CONTENT, HTTPStatus.NOT_FOUND):
        response.raise_for_status()
    registration.mark_deleted()


def make_e2e_provider_id(worker_name: str) -> ProviderId:
    """Build a provider ID that isolates xdist workers sharing one E2E server."""
    # regex: justified - collapses characters unsafe for a provider ID into a single hyphen
    normalized = re.sub(r"[^a-zA-Z0-9_-]+", "-", worker_name).strip("-")
    suffix = normalized or "single"
    return f"e2e-{suffix}"
