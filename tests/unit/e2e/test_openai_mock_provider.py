"""Unit tests for the E2E OpenAI mock provider's scripted stream contract.

The browser-level stop races are covered by the E2E scenarios; these tests pin
the deterministic building blocks those scenarios rely on: a ``ScriptGate``
holds back scripted chunks until the test releases it, a gate safety timeout
abandons the stream instead of hanging, and a client disconnect during a held
gate does not disturb the shared server.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Generator, Iterator
from typing import Any

import pytest
import requests
from pydantic import BaseModel, ConfigDict, Field

from tests.e2e import openai_mock_provider
from tests.e2e.openai_mock_provider import (
    E2EOpenAIProvider,
    E2EProviderRegistration,
    ScriptGate,
    run_e2e_openai_provider,
    smoke_test_e2e_openai_provider,
)
from tests.factories import validate_json_array, validate_json_object


class E2EModelArchitecture(BaseModel):
    """Provider metadata required to keep model discovery deterministic."""

    model_config = ConfigDict(extra="forbid")

    input_modalities: list[str]
    output_modalities: list[str]


class E2EModelResponse(BaseModel):
    """The model fields consumed by the model-list enrichment path."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1)
    context_length: int = Field(gt=0)
    architecture: E2EModelArchitecture


class E2EModelsResponse(BaseModel):
    """Validated response contract for the mock provider's model endpoint."""

    model_config = ConfigDict(extra="ignore")

    data: list[E2EModelResponse]


@pytest.fixture()
def provider() -> Generator[E2EOpenAIProvider]:
    yield from run_e2e_openai_provider()


class StreamCollector:
    """Collects SSE lines from a streaming response on a background thread.

    ``abort_after`` closes the response from the reader thread after that many
    lines, simulating a client abort. Closing from the reader thread matters:
    closing a streaming response from another thread blocks until the in-flight
    socket read times out.
    """

    def __init__(self, response: requests.Response, *, abort_after: int | None = None) -> None:
        self._response = response
        self._abort_after = abort_after
        self.lines: list[str] = []
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        # chunk_size=1: the mock frames streams with connection-close (no
        # Transfer-Encoding), and http.client's read(amt) blocks until amt
        # bytes or EOF. Reading byte-by-byte surfaces each SSE frame as it
        # arrives; the real backend consumes this stream via httpx2, which
        # reads available bytes and is unaffected.
        for raw in self._response.iter_lines(chunk_size=1):
            if raw:
                self.lines.append(raw.decode("utf-8"))
            if self._abort_after is not None and len(self.lines) >= self._abort_after:
                self._response.close()
                return

    def wait_for_line_count(self, count: int, timeout: float = 5.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if len(self.lines) >= count:
                return
            time.sleep(0.01)
        raise AssertionError(f"expected at least {count} SSE lines, got {self.lines}")

    def wait_for_finish(self, timeout: float = 5.0) -> None:
        self._thread.join(timeout=timeout)
        if self._thread.is_alive():
            raise AssertionError(f"stream did not finish, lines so far: {self.lines}")

    def payloads(self) -> list[dict[str, Any]]:
        payloads: list[dict[str, Any]] = []
        for line in self.lines:
            raw_payload = line.removeprefix("data: ").strip()
            if not line.startswith("data: ") or raw_payload == "[DONE]":
                continue
            payloads.append(validate_json_object(json.loads(raw_payload)))
        return payloads

    def contents(self) -> list[str]:
        contents: list[str] = []
        for payload in self.payloads():
            choices = validate_json_array(payload["choices"])
            delta = validate_json_object(choices[0]["delta"])
            content = delta.get("content")
            if content is not None:
                assert isinstance(content, str)
                contents.append(content)
        return contents


def start_stream(
    provider: E2EOpenAIProvider, prompt: str, *, abort_after: int | None = None
) -> tuple[requests.Response, StreamCollector]:
    response = requests.post(
        f"{provider.base_url}/chat/completions",
        json={
            "model": provider.wire_model_id,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
        },
        stream=True,
        timeout=10,
    )
    response.raise_for_status()
    return response, StreamCollector(response, abort_after=abort_after)


def test_model_listing_includes_local_metadata_for_deterministic_discovery(
    provider: E2EOpenAIProvider,
) -> None:
    response = requests.get(f"{provider.base_url}/models", timeout=10)
    response.raise_for_status()
    models = E2EModelsResponse.model_validate(response.json()).data

    assert [model.id for model in models] == [provider.provider_model_id]
    assert models[0].context_length > 0
    assert models[0].architecture.input_modalities == []
    assert models[0].architecture.output_modalities == []


def test_readiness_retries_transient_connection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = E2EOpenAIProvider()
    attempts = 0

    class ReadyResponse:
        def __enter__(self) -> ReadyResponse:
            return self

        def __exit__(self, *_args: object) -> None:
            return

        def raise_for_status(self) -> None:
            return

    def fake_get(url: str, *, timeout: float) -> ReadyResponse:
        nonlocal attempts
        attempts += 1
        assert url == f"{provider.base_url}/models"
        assert timeout == openai_mock_provider.PROVIDER_READINESS_REQUEST_TIMEOUT_SECONDS
        if attempts < 3:
            raise requests.ConnectionError("server is not accepting requests yet")

        return ReadyResponse()

    monkeypatch.setattr(openai_mock_provider.requests, "get", fake_get)

    def no_sleep(_seconds: float) -> None:
        return

    monkeypatch.setattr(openai_mock_provider.time, "sleep", no_sleep)
    try:
        provider._wait_for_readiness()
    finally:
        provider._server.server_close()

    assert attempts == 3


@pytest.mark.parametrize("transient_status", [500, 502, 503, 504])
def test_smoke_retries_transient_backend_error(
    monkeypatch: pytest.MonkeyPatch,
    transient_status: int,
) -> None:
    provider = E2EOpenAIProvider()
    session = requests.Session()
    first_response = _SmokeResponse(transient_status, [])
    second_response = _SmokeResponse(200, [b"data: {}"])
    responses = [first_response, second_response]

    def fake_post(_url: str, **_kwargs: object) -> _SmokeResponse:
        return responses.pop(0)

    monkeypatch.setattr(session, "post", fake_post)

    def no_sleep(_seconds: float) -> None:
        return

    monkeypatch.setattr(openai_mock_provider.time, "sleep", no_sleep)
    registration = E2EProviderRegistration(provider, session, {})
    try:
        smoke_test_e2e_openai_provider(
            base_url="http://backend",
            admin_credentials={},
            provider=provider,
            registration=registration,
        )
    finally:
        provider._server.server_close()

    assert responses == []
    assert first_response.closed
    assert second_response.closed


class _SmokeResponse:
    def __init__(self, status_code: int, lines: list[bytes]) -> None:
        self.status_code = status_code
        self._lines = lines
        self.closed = False

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"status={self.status_code}")

    def __enter__(self) -> _SmokeResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def iter_lines(self) -> Iterator[bytes]:
        return iter(self._lines)

    def close(self) -> None:
        self.closed = True


def test_gate_holds_tail_chunk_until_released(provider: E2EOpenAIProvider) -> None:
    gate = ScriptGate()
    provider.set_script("gate prompt", ["first chunk", gate, "tail chunk"])

    response, collector = start_stream(provider, "gate prompt")
    try:
        collector.wait_for_line_count(1)
        assert collector.contents() == ["first chunk"]
        # The gate, not wall-clock delay, owns timing: the tail stays withheld
        # until the test releases it.
        time.sleep(0.2)  # lint: allow-real-sleep - negative window; the deterministic gate cannot release itself
        assert collector.contents() == ["first chunk"]
        gate.release()
        collector.wait_for_finish()
    finally:
        response.close()
        gate.release()

    assert collector.contents() == ["first chunk", "tail chunk"]
    assert "data: [DONE]" in collector.lines
    assert collector.payloads()[-1]["choices"][0]["finish_reason"] == "stop"


def test_gate_safety_timeout_abandons_stream_without_done(provider: E2EOpenAIProvider) -> None:
    gate = ScriptGate(safety_timeout_seconds=1)
    provider.set_script("timeout prompt", ["first chunk", gate, "never sent"])

    response, collector = start_stream(provider, "timeout prompt")
    try:
        collector.wait_for_finish()
    finally:
        response.close()

    assert collector.contents() == ["first chunk"]
    assert "data: [DONE]" not in collector.lines


def test_release_after_client_disconnect_keeps_server_healthy(provider: E2EOpenAIProvider) -> None:
    gate = ScriptGate()
    provider.set_script("disconnect prompt", ["first chunk", gate, "tail chunk"])
    provider.set_script("healthy prompt", ["full answer"])

    _response, collector = start_stream(provider, "disconnect prompt", abort_after=1)
    collector.wait_for_finish()  # reads the first chunk, then aborts like the backend on Stop
    assert collector.contents() == ["first chunk"]
    gate.release()  # the mock resumes into a dead connection; it must not crash
    time.sleep(0.2)  # lint: allow-real-sleep - let the handler hit the closed connection before the health probe

    healthy_response, healthy_collector = start_stream(provider, "healthy prompt")
    try:
        healthy_collector.wait_for_finish()
    finally:
        healthy_response.close()

    assert healthy_collector.contents() == ["full answer"]
    assert "data: [DONE]" in healthy_collector.lines


def test_delay_seconds_script_still_streams_every_chunk(provider: E2EOpenAIProvider) -> None:
    provider.set_script("delay prompt", ["alpha", "beta"], delay_seconds=0.05)

    response, collector = start_stream(provider, "delay prompt")
    try:
        collector.wait_for_finish()
    finally:
        response.close()

    assert collector.contents() == ["alpha", "beta"]
    assert collector.payloads()[-1]["choices"][0]["finish_reason"] == "stop"


def test_unmatched_prompt_falls_back_to_default_script(provider: E2EOpenAIProvider) -> None:
    response, collector = start_stream(provider, "no script matches this prompt")
    try:
        collector.wait_for_finish()
    finally:
        response.close()

    assert collector.contents() == ["E2E mock response."]


def test_clear_scripts_prevents_script_state_leaking_between_tests(provider: E2EOpenAIProvider) -> None:
    provider.set_script("leaked prompt", ["stale answer"])
    provider.clear_scripts()

    assert provider._select_script({"messages": [{"role": "user", "content": "leaked prompt"}]}) == [
        "E2E mock response."
    ]


def test_script_selection_prefers_specific_key_within_latest_message(provider: E2EOpenAIProvider) -> None:
    provider.set_script("shared prompt", ["specific answer"])
    provider.set_script("shared", ["broad answer"])

    assert provider._select_script({"messages": [{"role": "user", "content": "shared prompt"}]}) == ["specific answer"]


def test_script_selection_prefers_latest_message_before_key_specificity(provider: E2EOpenAIProvider) -> None:
    provider.set_script("user prompt", ["assistant prefix"])
    provider.set_script("assistant prefix", ["continuation answer"])

    assert provider._select_script(
        {
            "messages": [
                {"role": "user", "content": "user prompt"},
                {"role": "assistant", "content": "assistant prefix"},
            ]
        }
    ) == ["continuation answer"]
