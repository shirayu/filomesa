"""Streaming response assembly for assistant continuation."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface, ProviderRequestOptionsCapability
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.durable_action_contract import DurableControlFrame
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.generation_record import GenerationContextSelection, GenerationRequestSnapshot
from filomesa.domain.value_objects.identifiers import DurationSeconds, WireModelId
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.usecase.chat.continuation_stream_metadata import StreamMetadata, build_persisted_metadata_chunk
from filomesa.usecase.chat.continuation_streaming_finalize import (
    ContinuationStreamContext,
    finalize_provider_failed_continuation,
    finalize_stopped_continuation,
    persist_completed_continuation,
    persist_stopped_continuation_partial,
)
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.durable_action_heartbeat import DurableActionHeartbeat, UnitOfWorkFactory
from filomesa.usecase.chat.durable_action_settlement import settle_claimed_action_fallback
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
from filomesa.usecase.common.persisted_mutation_execution import PersistedContinuationMessageResult


def build_replay_response_generator(
    replay_result: PersistedContinuationMessageResult,
    control_frame: DurableControlFrame | None = None,
) -> AsyncGenerator[ChatStreamEvent]:
    async def response_generator() -> AsyncGenerator[ChatStreamEvent]:
        if control_frame is not None:
            yield control_frame_event(control_frame)
        yield build_persisted_metadata_chunk(
            metadata=StreamMetadata(),
            persisted_message=replay_result.message,
            deleted_source_message_id=replay_result.deleted_source_message_id,
            session_revision=replay_result.session_revision,
            evidence=replay_result.evidence,
        )

    return response_generator()


async def _stream_provider_chunks(
    ctx: ContinuationStreamContext,
    provider_iterator: AsyncGenerator[ChatStreamEvent],
    stream_state: AssistantStreamState,
    chat_prompt_config: ChatPromptConfig | None,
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
        if not stream_state.capture(chunk, chat_prompt_config):
            continue
        yield chunk


def _start_heartbeat(ctx: ContinuationStreamContext) -> None:
    if ctx.heartbeat is not None:
        ctx.heartbeat.start()


async def _stop_heartbeat(ctx: ContinuationStreamContext) -> None:
    if ctx.heartbeat is not None:
        await ctx.heartbeat.stop()


async def _stream_happy_path(
    ctx: ContinuationStreamContext,
    provider: LLMProviderInterface,
    provider_messages: list[ProviderMessage],
    model_name: str,
    model_reference: WireModelId,
    params: ChatParams,
    chat_prompt_config: ChatPromptConfig | None,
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
            messages=provider_messages,
            model=model_name,
            params=params,
            model_reference=model_reference,
        )
    elif isinstance(provider, ProviderRequestOptionsCapability):
        provider_iterator = provider.stream_chat_with_request_options(
            provider_messages,
            model_name,
            params,
            model_reference,
            provider_request_options,
        )
    else:
        raise AppException(ProviderErrorCode.REQUEST_OPTIONS_INVALID, "Provider does not support request options")
    async for chunk in _stream_provider_chunks(ctx, provider_iterator, stream_state, chat_prompt_config):
        yield chunk

    if stream_state.stream_failed:
        async for chunk in finalize_provider_failed_continuation(ctx, stream_state):
            yield chunk
        return

    if ctx.stop_was_requested:
        async for chunk in finalize_stopped_continuation(ctx, stream_state):
            yield chunk
        return

    async for output_chunk in persist_completed_continuation(ctx, stream_state):
        yield output_chunk


async def _response_generator(
    ctx: ContinuationStreamContext,
    provider: LLMProviderInterface,
    provider_messages: list[ProviderMessage],
    model_name: str,
    model_reference: WireModelId,
    params: ChatParams,
    chat_prompt_config: ChatPromptConfig | None,
    stream_state: AssistantStreamState,
    control_frame: DurableControlFrame | None = None,
    provider_request_options: ProviderRequestOptions | None = None,
) -> AsyncGenerator[ChatStreamEvent]:
    try:
        async for chunk in _stream_happy_path(
            ctx,
            provider,
            provider_messages,
            model_name,
            model_reference,
            params,
            chat_prompt_config,
            stream_state,
            control_frame,
            provider_request_options,
        ):
            yield chunk
    except asyncio.CancelledError:
        # A real client disconnect. Unlike the stop-requested path above, there is no
        # HTTP response left to complete, so this still propagates after persisting and
        # resolving the registry (same contract as send's _response_generator).
        ctx.begin_terminalization()
        await persist_stopped_continuation_partial(ctx, stream_state)
        raise
    except GeneratorExit:
        ctx.begin_terminalization()
        await persist_stopped_continuation_partial(ctx, stream_state)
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
        if ctx.durable_action is not None and not ctx.terminalization_started:
            await settle_claimed_action_fallback(
                uow=ctx.uow,
                action=ctx.durable_action,
                result={"status": "provider-failed"},
                resource_supervisor=ctx.resource_supervisor,
            )
        resolve_stream_stop_failed(
            ctx.stream_registry, session_id=ctx.session_id, assistant_message_id=ctx.assistant_message_id, error=e
        )
        raise
    finally:
        await _stop_heartbeat(ctx)


def build_response_generator(
    *,
    uow: UnitOfWorkInterface,
    provider: LLMProviderInterface,
    provider_messages: list[ProviderMessage],
    model_name: str,
    model_reference: WireModelId,
    params: ChatParams,
    request: ContinueAssistantMessageUseCaseRequest,
    source_message: ChatMessage,
    has_images: bool,
    chat_prompt_config: ChatPromptConfig | None,
    provider_request_options: ProviderRequestOptions | None,
    abort_persist_timeout_seconds: DurationSeconds,
    logger: logging.Logger,
    stream_registry: ChatStreamRegistryInterface | None = None,
    durable_action: DurableActionRecord | None = None,
    uow_factory: UnitOfWorkFactory | None = None,
    control_frame: DurableControlFrame | None = None,
    resource_supervisor: RuntimeResourceSupervisorInterface | None = None,
    context_selection: GenerationContextSelection | None = None,
) -> AsyncGenerator[ChatStreamEvent]:
    edited_content = request.edited_content
    assistant_prefix = edited_content if edited_content is not None else source_message.text_content
    heartbeat = (
        DurableActionHeartbeat(uow_factory=uow_factory, action=durable_action)
        if durable_action is not None and uow_factory is not None
        else None
    )
    ctx = ContinuationStreamContext(
        uow=uow,
        session_id=request.session_id,
        assistant_message_id=request.assistant_message_id,
        request=request,
        source_message=source_message,
        assistant_prefix=assistant_prefix,
        abort_persist_timeout_seconds=abort_persist_timeout_seconds,
        logger=logger,
        stream_registry=stream_registry,
        has_images=has_images,
        durable_action=durable_action,
        heartbeat=heartbeat,
        resource_supervisor=resource_supervisor,
    )
    return _response_generator(
        ctx,
        provider,
        provider_messages,
        model_name,
        model_reference,
        params,
        chat_prompt_config,
        AssistantStreamState(
            context_selection,
            chat_prompt_config,
            GenerationRequestSnapshot(
                model=model_reference, chat_params=params, provider_request_options=provider_request_options
            ),
        ),
        control_frame,
        provider_request_options,
    )
