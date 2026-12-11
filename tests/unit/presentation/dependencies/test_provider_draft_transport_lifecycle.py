"""Draft checks borrow the application-owned OpenAI transport on every outcome."""

import asyncio

import httpx2
import pytest
from fastapi import FastAPI, Request

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.presentation.dependencies.provider_usecase_dependencies import get_test_provider_draft_model_usecase
from filomesa.usecase.provider.test_draft_model import ProviderDraftModelTestUseCaseRequest
from tests.factories import make_typed_double


class _TrackedAsyncClient(httpx2.AsyncClient):
    def __init__(self, transport: httpx2.AsyncBaseTransport) -> None:
        super().__init__(transport=transport)
        self.close_calls = 0

    async def aclose(self) -> None:
        self.close_calls += 1
        await super().aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["success", "failure", "timeout", "cancel"])
async def test_draft_model_outcomes_keep_composition_transport_open(outcome: str) -> None:
    request_started = asyncio.Event()
    never = asyncio.Event()

    async def respond(request: httpx2.Request) -> httpx2.Response:
        request_started.set()
        if outcome == "cancel":
            await never.wait()
        if outcome == "timeout":
            raise httpx2.ReadTimeout("upstream timed out", request=request)
        if outcome == "failure":
            return httpx2.Response(503, json={"error": {"message": "unavailable"}})
        return httpx2.Response(
            200,
            json={"object": "list", "data": [{"id": "model-a", "object": "model", "created": 0, "owned_by": "test"}]},
        )

    openai_http_client = _TrackedAsyncClient(transport=httpx2.MockTransport(respond))
    model_management_client = httpx2.AsyncClient()
    app = FastAPI()
    app.state.openai_http_client = openai_http_client
    app.state.storage_service = None
    request_context = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/providers/test-draft-model",
            "raw_path": b"/providers/test-draft-model",
            "query_string": b"",
            "headers": [],
            "client": ("testclient", 1),
            "server": ("testserver", 80),
            "app": app,
        }
    )
    usecase = await get_test_provider_draft_model_usecase(
        request=request_context,
        uow=make_typed_double(UnitOfWorkInterface),  # Draft execution skips persistence without provider_id.
        httpx_client=model_management_client,
    )
    draft_request = ProviderDraftModelTestUseCaseRequest(
        provider_type="openai_compatible",
        base_url="https://provider.example/v1",
        timeout_seconds=30,
    )

    try:
        if outcome == "cancel":
            task = asyncio.create_task(usecase.execute(draft_request))
            await asyncio.wait_for(request_started.wait(), timeout=1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        elif outcome == "success":
            result = await usecase.execute(draft_request)
            assert result.models == ["model-a"]
        else:
            with pytest.raises(AppException) as exc_info:
                await usecase.execute(draft_request)
            expected_code = (
                ProviderErrorCode.DRAFT_TEST_TIMEOUT
                if outcome == "timeout"
                else ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE
            )
            assert exc_info.value.error_code is expected_code

        assert openai_http_client.close_calls == 0
        assert not openai_http_client.is_closed
    finally:
        await openai_http_client.aclose()
        await model_management_client.aclose()

    assert openai_http_client.close_calls == 1
