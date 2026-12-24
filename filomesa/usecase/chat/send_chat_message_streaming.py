"""Streaming response assembly for sending chat messages."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.background_task_supervisor import BackgroundTaskSupervisorInterface
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface, ProviderRequestOptionsCapability
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent, StreamMetadataEvent
from filomesa.domain.value_objects.durable_action_contract import DurableControlFrame
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.generation_record import GenerationContextSelection, GenerationRequestSnapshot
from filomesa.domain.value_objects.identifiers import DurationSeconds, MessageId, SessionId, UserId, WireModelId
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.usecase.chat.durable_action_heartbeat import DurableActionHeartbeat, UnitOfWorkFactory
from filomesa.usecase.chat.durable_action_settlement import settle_claimed_action_fallback
from filomesa.usecase.chat.send_chat_message_streaming_finalize import (
    StreamContext,
    finalize_provider_failed_stream,
    finalize_stop_requested_stream,
    persist_completed_stream,
    persist_partial_and_resolve_stop,
)
from filomesa.usecase.chat.stream_control_frame import control_frame_event
from filomesa.usecase.chat.stream_persistence import AssistantStreamState
from filomesa.usecase.chat.stream_stop_lifecycle import (
    HeartbeatFailedError,
    LeaseLostError,
    StopRequestedError,
    next_chunk_or_stop,
    raise_runtime_failure,
)
from filomesa.usecase.chat.stream_stop_registration import register_stream_for_stop, resolve_stream_stop_failed
from filomesa.usecase.common.persisted_mutation_execution import PersistedMutationExecutionEvidence


def _attach_context_selection(
    chunk: ChatStreamEvent,
    context_selection: GenerationContextSelection | None,
    chat_prompt_config: ChatPromptConfig | None,
) -> ChatStreamEvent:
    """Attach backend-owned prompt provenance to provider generation metadata."""
    if not isinstance(chunk, StreamMetadataEvent) or (context_selection is None and chat_prompt_config is None):
        return chunk
    generation_request = chunk.generation_request or GenerationRequestSnapshot()
    return chunk.model_copy(
        update={
            "generation_request": generation_request.with_context_provenance(
                context_selection=context_selection,
                chat_prompt_config=chat_prompt_config,
            )
        }
    )


async def _stream_provider_chunks(
    ctx: StreamContext,
    provider_iterator: AsyncGenerator[ChatStreamEvent],
    stream_state: AssistantStreamState,
) -> AsyncGenerator[ChatStreamEvent]:
    """Yield captured provider chunks until the stream ends or a stop is requested.

    Sets ctx.stop_was_requested so the caller can distinguish "provider exhausted" from
    "a stop/finalize API request won the race" after this generator is drained.
    """
    while True:
        try:
            chunk = await next_chunk_or_stop(
                provider_iterator,
                ctx.stream_registry,
                ctx.session_id,
                ctx.assistant_message_id,
                ctx.heartbeat.wait_for_signal if ctx.heartbeat is not None else None,
            )
        except StopAsyncIteration:
            return
        except StopRequestedError:
            ctx.stop_was_requested = True
            return
        except Exception:
            # The observed failure decides the outcome; settlement still proves the action fence.
            if stream_state.stream_failed:
                return
            raise
        chunk = _attach_context_selection(chunk, ctx.context_selection, ctx.chat_prompt_config)
        if not stream_state.capture(chunk, None):
            continue
        yield chunk


def _start_heartbeat(ctx: StreamContext) -> None:
    if ctx.heartbeat is not None:
        ctx.heartbeat.start()


async def _stop_heartbeat(ctx: StreamContext) -> None:
    if ctx.heartbeat is not None:
        await ctx.heartbeat.stop()


async def stream_happy_path(
    ctx: StreamContext,
    provider: LLMProviderInterface,
    ordered_history: list[ProviderMessage],
    model_name: str,
    model_reference: WireModelId,
    params: ChatParams,
    stream_state: AssistantStreamState,
    control_frame: DurableControlFrame | None = None,
    provider_request_options: ProviderRequestOptions | None = None,
) -> AsyncGenerator[ChatStreamEvent]:
    register_stream_for_stop(
        ctx.stream_registry, session_id=ctx.session_id, assistant_message_id=ctx.assistant_message_id
    )
    _start_heartbeat(ctx)
    if control_frame is not None:
        yield control_frame_event(control_frame)
    if provider_request_options is None:
        provider_iterator = provider.stream_chat_from_messages(
            messages=ordered_history, model=model_name, params=params, model_reference=model_reference
        )
    elif isinstance(provider, ProviderRequestOptionsCapability):
        provider_iterator = provider.stream_chat_with_request_options(
            ordered_history,
            model_name,
            params,
            model_reference,
            provider_request_options,
        )
    else:
        raise AppException(ProviderErrorCode.REQUEST_OPTIONS_INVALID, "Provider does not support request options")
    async for chunk in _stream_provider_chunks(ctx, provider_iterator, stream_state):
        yield chunk

    if stream_state.stream_failed:
        async for chunk in finalize_provider_failed_stream(ctx, stream_state):
            yield chunk
        return

    if ctx.stop_was_requested:
        async for chunk in finalize_stop_requested_stream(ctx, stream_state):
            yield chunk
        return

    async for output_chunk in persist_completed_stream(ctx, stream_state):
        yield output_chunk


async def _response_generator(
    ctx: StreamContext,
    provider: LLMProviderInterface,
    ordered_history: list[ProviderMessage],
    model_name: str,
    model_reference: WireModelId,
    params: ChatParams,
    stream_state: AssistantStreamState,
    control_frame: DurableControlFrame | None = None,
    provider_request_options: ProviderRequestOptions | None = None,
) -> AsyncGenerator[ChatStreamEvent]:
    try:
        async for chunk in stream_happy_path(
            ctx,
            provider,
            ordered_history,
            model_name,
            model_reference,
            params,
            stream_state,
            control_frame,
            provider_request_options,
        ):
            yield chunk
    except asyncio.CancelledError:
        # A real client disconnect (browser closed, network drop). Unlike the
        # stop-requested path above, there is no HTTP response left to complete,
        # so this still propagates after persisting and resolving the registry.
        ctx.begin_terminalization()
        await persist_partial_and_resolve_stop(ctx, stream_state)
        raise
    except GeneratorExit:
        ctx.begin_terminalization()
        await persist_partial_and_resolve_stop(ctx, stream_state)
        raise
    except (LeaseLostError, HeartbeatFailedError) as error:
        resolve_stream_stop_failed(
            ctx.stream_registry,
            session_id=ctx.session_id,
            assistant_message_id=ctx.assistant_message_id,
            error=error,
        )
        raise_runtime_failure(error)
    except Exception as e:
        ctx.logger.exception("Chat stream finalization failed")
        if ctx.durable_action is not None and not ctx.terminalization_started:
            await settle_claimed_action_fallback(
                uow=ctx.uow,
                action=ctx.durable_action,
                result={"status": "provider-failed"},
                resource_supervisor=ctx.resource_supervisor,
            )
        resolve_stream_stop_failed(
            ctx.stream_registry,
            session_id=ctx.session_id,
            assistant_message_id=ctx.assistant_message_id,
            error=e,
        )
        raise
    finally:
        if not ctx.terminalization_started and stream_state.has_unsaved_outcome():
            ctx.begin_terminalization()
            await persist_partial_and_resolve_stop(ctx, stream_state)
        await _stop_heartbeat(ctx)


def build_response_generator(
    *,
    uow: UnitOfWorkInterface,
    provider: LLMProviderInterface,
    ordered_history: list[ProviderMessage],
    model_name: str,
    model_reference: WireModelId,
    params: ChatParams,
    provider_request_options: ProviderRequestOptions | None = None,
    session_id: SessionId,
    user_id: UserId,
    assistant_message_id: MessageId,
    parent_message_id: MessageId,
    user_message_evidence: PersistedMutationExecutionEvidence,
    has_images: bool,
    abort_persist_timeout_seconds: DurationSeconds,
    logger: logging.Logger,
    stream_registry: ChatStreamRegistryInterface | None = None,
    durable_action: DurableActionRecord | None = None,
    uow_factory: UnitOfWorkFactory | None = None,
    control_frame: DurableControlFrame | None = None,
    resource_supervisor: RuntimeResourceSupervisorInterface | None = None,
    background_task_supervisor: BackgroundTaskSupervisorInterface | None = None,
    context_selection: GenerationContextSelection | None = None,
    chat_prompt_config: ChatPromptConfig | None = None,
) -> AsyncGenerator[ChatStreamEvent]:
    heartbeat = (
        DurableActionHeartbeat(uow_factory=uow_factory, action=durable_action)
        if durable_action is not None and uow_factory is not None
        else None
    )
    ctx = StreamContext(
        uow=uow,
        session_id=session_id,
        user_id=user_id,
        assistant_message_id=assistant_message_id,
        parent_message_id=parent_message_id,
        user_message_evidence=user_message_evidence,
        abort_persist_timeout_seconds=abort_persist_timeout_seconds,
        logger=logger,
        stream_registry=stream_registry,
        has_images=has_images,
        durable_action=durable_action,
        heartbeat=heartbeat,
        resource_supervisor=resource_supervisor,
        context_selection=context_selection,
        chat_prompt_config=chat_prompt_config,
    )
    stream_state = AssistantStreamState(
        context_selection,
        chat_prompt_config,
        GenerationRequestSnapshot(
            model=model_reference, chat_params=params, provider_request_options=provider_request_options
        ),
    )
    if durable_action is not None and background_task_supervisor is not None:
        from filomesa.usecase.chat.send_chat_message_streaming_detached import detached_durable_response_generator

        return detached_durable_response_generator(
            supervisor=background_task_supervisor,
            ctx=ctx,
            provider=provider,
            ordered_history=ordered_history,
            model_name=model_name,
            model_reference=model_reference,
            params=params,
            provider_request_options=provider_request_options,
            stream_state=stream_state,
            control_frame=control_frame,
        )
    return _response_generator(
        ctx,
        provider,
        ordered_history,
        model_name,
        model_reference,
        params,
        stream_state,
        control_frame,
        provider_request_options,
    )
