"""A provider failure saves its answer and closes its action in one step, on every durable stream.

The expected rows are written out from the reviewed boundary table: what remains when the save succeeds, when
only the fallback succeeds, when neither does, when the action lost its fence, and when settlement repeats.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any
from unittest.mock import MagicMock

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent, StreamErrorEvent, StreamMetadataEvent
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.durable_action import DurableActionRepositoryImpl
from filomesa.infrastructure.maintenance.supervisor import BackgroundTaskSupervisor
from filomesa.infrastructure.providers.openai_payload_builder import prepare_openai_api_messages
from filomesa.usecase.chat import continuation_streaming_finalize, send_chat_message_streaming_finalize
from filomesa.usecase.chat.stream_failure_persistence import finalize_failed_stream, settle_disconnected_failure
from tests.integration.provider_failure_support import (
    DONE,
    MODEL,
    FailureEnv,
    ProviderStream,
    frame_kinds,
    load_failure,
    replay,
    text_chunk,
)

FAILED_RESULT = {"status": "persisted", "partial": False, "failed": True}
FALLBACK_RESULT = {"status": "provider-failed"}


@pytest_asyncio.fixture
async def env(integration_database_url: str) -> AsyncGenerator[FailureEnv]:
    engine = create_async_engine(integration_database_url)
    yield FailureEnv(async_sessionmaker(engine, expire_on_commit=False))
    await engine.dispose()


async def _drain(stream: AsyncGenerator[ChatStreamEvent]) -> list[ChatStreamEvent]:
    return [event async for event in stream]


def _expected_failure(error: StreamErrorEvent) -> dict[str, Any]:
    return {
        "source": "server_observed",
        "error_id": str(error.data.error.error_id),
        "error_code": "error.externalApi.openaiStreamInterrupted",
        "phase": "provider_load_eof",
    }


def _present(value: dict[str, Any]) -> dict[str, Any]:
    return {key: item for key, item in value.items() if item is not None}


@pytest.mark.asyncio
@pytest.mark.parametrize("detached", [False, True], ids=["direct", "detached"])
@pytest.mark.parametrize("output", ["partial", ""], ids=["with-output", "without-output"])
async def test_send_failure_is_saved_and_the_next_send_follows(env: FailureEnv, output: str, detached: bool) -> None:
    await env.seed()
    supervisor = BackgroundTaskSupervisor(shutdown_grace_seconds=5) if detached else None
    error = load_failure()
    chunks = [text_chunk(output)] if output else []

    events = await _drain(await env.send(replay(*chunks, error, DONE), supervisor=supervisor))

    assert frame_kinds(events) == ["control", *(["provider_chunk"] if output else []), "metadata", "error", "done"]
    metadata = next(event for event in events if isinstance(event, StreamMetadataEvent))
    assert metadata.session_revision == 3
    assert metadata.persisted_message is not None
    assert metadata.persisted_message.id == env.assistant_id
    assert await env.settlement() == (3, "settled", env.assistant_id, "closed", FAILED_RESULT)
    saved = (await env.messages())[env.assistant_id]
    assert (saved["text_content"], saved["parent"]) == (output, env.question_id)
    assert _present(_present(saved["generation_result"])["failure"]) == _expected_failure(error)
    assert saved["generation_request"]["model"] == MODEL
    assert saved["generation_request"]["chat_params"]["temperature"] == 0.25

    failed_id = env.assistant_id
    follow_up = await env.send(
        replay(text_chunk("answer"), DONE), content="again", parent_id=failed_id, revision=3, supervisor=supervisor
    )
    assert frame_kinds(await _drain(follow_up))[-2:] == ["metadata", "done"]
    wire = prepare_openai_api_messages(env.provider.stream_chat_from_messages.call_args.kwargs["messages"])
    assert [message["content"] for message in wire] == ["question", *([output] if output else []), "again"]
    if supervisor is not None:
        await supervisor.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("delete_source", [False, True], ids=["keep-source", "delete-source"])
@pytest.mark.parametrize(
    ("edited", "output", "body"),
    [(None, "B", "AB"), (None, "", "A"), ("A'", "B", "A'B"), ("A'", "", "A'")],
)
async def test_continuation_failure_keeps_its_source_and_prefix(
    env: FailureEnv, edited: str | None, output: str, body: str, delete_source: bool
) -> None:
    await env.seed(source_text="A")
    error = load_failure()
    chunks = [text_chunk(output)] if output else []

    events = await _drain(
        await env.continue_source(replay(*chunks, error, DONE), delete_source=delete_source, edited_content=edited)
    )

    assert frame_kinds(events)[-3:] == ["metadata", "error", "done"]
    metadata = next(event for event in events if isinstance(event, StreamMetadataEvent))
    assert metadata.session_revision == 2
    assert metadata.persisted_message is not None
    assert metadata.persisted_message.deleted_source_message_id is None
    assert await env.settlement() == (2, "settled", env.assistant_id, "closed", FAILED_RESULT)
    messages = await env.messages()
    assert set(messages) == {env.question_id, env.source_id, env.assistant_id}
    assert messages[env.source_id]["text_content"] == "A"
    saved = messages[env.assistant_id]
    assert (saved["text_content"], saved["parent"], saved["source"]) == (body, env.question_id, env.source_id)
    assert (saved["deleted_source"], saved["snapshot"]) == (None, None)
    assert _present(_present(saved["generation_result"])["failure"]) == _expected_failure(error)
    assert saved["generation_request"]["model"] == MODEL
    assert saved["generation_request"]["chat_params"]["temperature"] == 0.25


@pytest.mark.asyncio
@pytest.mark.parametrize("delete_source", [False, True])
async def test_completed_continuation_still_honors_the_delete_request(env: FailureEnv, delete_source: bool) -> None:
    await env.seed(source_text="A")

    await _drain(await env.continue_source(replay(text_chunk("B"), DONE), delete_source=delete_source))

    messages = await env.messages()
    assert (env.source_id in messages) is not delete_source
    assert messages[env.assistant_id]["text_content"] == "AB"
    assert await env.settlement() == (
        2,
        "settled",
        env.assistant_id,
        "closed",
        {"status": "persisted", "partial": False},
    )


StartStream = Callable[[FailureEnv, ProviderStream], Awaitable[AsyncGenerator[ChatStreamEvent]]]


async def _start_send(env: FailureEnv, stream: ProviderStream) -> AsyncGenerator[ChatStreamEvent]:
    await env.seed()
    return await env.send(stream)


async def _start_continuation(env: FailureEnv, stream: ProviderStream) -> AsyncGenerator[ChatStreamEvent]:
    await env.seed(source_text="A")
    return await env.continue_source(stream, delete_source=True)


STREAMS = [pytest.param(_start_send, 2, id="send"), pytest.param(_start_continuation, 1, id="continuation")]


def _leaf(env: FailureEnv, start: StartStream) -> Any:
    """The selection an action falls back to: the sent question, or the answer being continued."""
    return env.question_id if start is _start_send else env.source_id


@pytest.mark.asyncio
@pytest.mark.parametrize(("start", "opened_revision"), STREAMS)
async def test_unsaved_failure_falls_back_without_a_message(
    env: FailureEnv, monkeypatch: pytest.MonkeyPatch, start: StartStream, opened_revision: int
) -> None:
    stream = await start(env, replay(text_chunk("B"), load_failure(), DONE))
    original = ChatMessageRepositoryImpl.add_session_message

    async def reject_answers(self: ChatMessageRepositoryImpl, session_id: Any, message: Any) -> Any:
        await original(self, session_id, message)
        assert message.role == MessageRole.ASSISTANT
        raise AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "cannot save")

    monkeypatch.setattr(ChatMessageRepositoryImpl, "add_session_message", reject_answers)

    events = await _drain(stream)

    assert frame_kinds(events) == ["control", "provider_chunk", "error", "done"]
    assert env.assistant_id not in await env.messages()
    assert await env.settlement() == (opened_revision, "settled", _leaf(env, start), "closed", FALLBACK_RESULT)


@pytest.mark.asyncio
@pytest.mark.parametrize(("start", "opened_revision"), STREAMS)
async def test_interrupted_settlement_leaves_the_action_to_lease_expiry(
    env: FailureEnv, monkeypatch: pytest.MonkeyPatch, start: StartStream, opened_revision: int
) -> None:
    """Neither the save nor the fallback commits, so nothing of the already written answer remains."""
    error = load_failure()
    stream = await start(env, replay(text_chunk("B"), error, DONE))

    async def lose_database(*_args: object, **_kwargs: object) -> bool:
        raise AppException(DatabaseErrorCode.CONNECTION_ERROR, "database went away")

    monkeypatch.setattr(DurableActionRepositoryImpl, "terminalize_action", lose_database)

    received: list[ChatStreamEvent] = []
    with pytest.raises(AppException, match="database went away"):
        async for event in stream:
            received.append(event)

    assert received[-1] == error
    assert env.assistant_id not in await env.messages()
    revision, status, _, state, result = await env.settlement()
    assert (revision, status, state, result) == (opened_revision, "unsettled", "claimed", None)


@pytest.mark.asyncio
@pytest.mark.parametrize(("start", "opened_revision"), STREAMS)
async def test_lost_fence_commits_nothing(env: FailureEnv, start: StartStream, opened_revision: int) -> None:
    async def fail_after_losing_the_fence(*_args: object, **_kwargs: object) -> AsyncGenerator[ChatStreamEvent]:
        yield text_chunk("B")
        await env.reassign_fence()
        yield load_failure()
        yield DONE

    stream = await start(env, fail_after_losing_the_fence)

    with pytest.raises(AppException):
        await _drain(stream)

    assert env.assistant_id not in await env.messages()
    revision, status, _, state, result = await env.settlement()
    assert (revision, status, state, result) == (opened_revision, "unsettled", "claimed", None)


@pytest.mark.asyncio
@pytest.mark.parametrize(("start", "opened_revision"), STREAMS)
async def test_repeated_settlement_changes_nothing(
    env: FailureEnv, monkeypatch: pytest.MonkeyPatch, start: StartStream, opened_revision: int
) -> None:
    """An interrupted settlement that had committed is repeated without a second answer or a fallback."""
    calls: list[tuple[Any, Any, Any]] = []

    def record(ctx: Any, stream_state: Any, persist: Any) -> AsyncGenerator[ChatStreamEvent]:
        calls.append((ctx, stream_state, persist))
        return finalize_failed_stream(ctx, stream_state, persist)

    monkeypatch.setattr(send_chat_message_streaming_finalize, "finalize_failed_stream", record)
    monkeypatch.setattr(continuation_streaming_finalize, "finalize_failed_stream", record)
    await _drain(await start(env, replay(text_chunk("B"), load_failure(), DONE)))
    before = (await env.messages(), await env.settlement())
    ((ctx, stream_state, persist),) = calls
    stream_state.failure_settled = False
    ctx.resource_supervisor = MagicMock(spec=RuntimeResourceSupervisorInterface)

    await settle_disconnected_failure(ctx, stream_state, persist)

    assert (await env.messages(), await env.settlement()) == before
    assert before[1] == (opened_revision + 1, "settled", env.assistant_id, "closed", FAILED_RESULT)
    # A fallback here would read the advanced revision as a corrupt graph and take the process down.
    ctx.resource_supervisor.emit_runtime_resource_fatal.assert_not_called()


def _fail_then_hang(observed: asyncio.Event) -> ProviderStream:
    async def stream(*_args: object, **_kwargs: object) -> AsyncGenerator[ChatStreamEvent]:
        yield text_chunk("B")
        yield load_failure()
        observed.set()
        await asyncio.Event().wait()

    return stream


@pytest.mark.asyncio
@pytest.mark.parametrize(("start", "opened_revision"), STREAMS)
@pytest.mark.parametrize("interruption", ["disconnect", "stop"])
async def test_observed_failure_outranks_a_later_interruption(
    env: FailureEnv, start: StartStream, opened_revision: int, interruption: str
) -> None:
    observed = asyncio.Event()
    consumer = asyncio.create_task(_drain(await start(env, _fail_then_hang(observed))))
    await asyncio.wait_for(observed.wait(), timeout=5)

    if interruption == "disconnect":
        consumer.cancel()
        with pytest.raises(asyncio.CancelledError):
            await consumer
    else:
        # The stream did not end as a stop, so the requester reads the settled outcome from the database.
        with pytest.raises(AppException):
            await env.registry.request_stop(session_id=env.session_id, assistant_message_id=env.assistant_id)
        assert frame_kinds(await consumer)[-2:] == ["metadata", "error"]

    assert await env.settlement() == (opened_revision + 1, "settled", env.assistant_id, "closed", FAILED_RESULT)
    result = (await env.messages())[env.assistant_id]["generation_result"]
    assert _present(result)["failure"]["phase"] == "provider_load_eof"
    assert result.get("finish_reason") is None


@pytest.mark.asyncio
@pytest.mark.parametrize(("start", "opened_revision"), STREAMS)
async def test_observed_failure_outranks_a_later_provider_exception(
    env: FailureEnv, start: StartStream, opened_revision: int
) -> None:
    async def fail_twice(*_args: object, **_kwargs: object) -> AsyncGenerator[ChatStreamEvent]:
        yield load_failure()
        raise RuntimeError("cleanup failed")

    events = await _drain(await start(env, fail_twice))

    assert frame_kinds(events) == ["control", "metadata", "error"]
    assert await env.settlement() == (opened_revision + 1, "settled", env.assistant_id, "closed", FAILED_RESULT)
