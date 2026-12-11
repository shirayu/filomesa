"""Runtime history endpoint request-boundary tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.content_part import ContentPartType, InputAudioPart
from filomesa.domain.value_objects.durable_runtime_contract import (
    EmptyRuntimeSelectionKind,
    RuntimeHistorySettledStatus,
    RuntimeHistoryUnsettledStatus,
    SelectedLeafRuntimeSelectionKind,
)
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.runtime_history_contract import (
    EmptySelection,
    RuntimeHistorySettled,
    RuntimeHistoryUnsettled,
    SelectedLeaf,
)
from filomesa.presentation.api.runtime_history import get_runtime_history, probe_runtime_history
from filomesa.presentation.schemas.responses.runtime_history import RuntimeHistorySettledResponse
from filomesa.usecase.chat.get_runtime_history import GetRuntimeHistoryRequest, GetRuntimeHistorySettledResult


class CapturingUseCase:
    def __init__(self, result: object) -> None:
        self.result = result
        self.requests: list[GetRuntimeHistoryRequest] = []

    async def execute(self, request: GetRuntimeHistoryRequest) -> object:
        self.requests.append(request)
        return self.result


@pytest.mark.asyncio
async def test_runtime_history_endpoint_binds_authenticated_user_to_usecase_request() -> None:
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    usecase = CapturingUseCase(
        GetRuntimeHistorySettledResult(
            history=RuntimeHistorySettled(
                status=RuntimeHistorySettledStatus.SETTLED,
                session_id=session_id,
                revision=2,
                settlement_generation=1,
                selection=EmptySelection(kind=EmptyRuntimeSelectionKind.EMPTY),
                messages=(),
                workflow_history=(),
            ),
            media_part_metadata={},
        )
    )

    result = await get_runtime_history(
        session_id=session_id,
        current_user=User(id=user_id, username="runtime-user"),
        usecase=usecase,  # pyright: ignore[reportArgumentType]  # test double stands in for the concrete use case
    )

    assert isinstance(result, RuntimeHistorySettledResponse)
    assert result.session_id == session_id
    assert result.messages == ()
    assert usecase.requests[0].session_id == session_id
    assert usecase.requests[0].user_id == user_id


@pytest.mark.asyncio
async def test_runtime_history_endpoint_resolves_media_urls_for_input_audio_parts() -> None:
    """Regression: reloading runtime history must not drop display/full/download URLs for input_audio parts.

    Without converting the raw domain messages through the same path the save-response uses
    (mappers.build_chat_message_response), a reloaded input_audio part has no display_url and the frontend
    renders "Audio unavailable" even though the message was sent successfully.
    """
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    message_id = uuid.uuid4()
    media_asset_id = uuid.uuid4()
    message = ChatMessage(
        id=message_id,
        role=MessageRole.USER,
        parts=[
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO,
                media_asset_id=media_asset_id,
                media_type="audio/wav",
                format="wav",
            )
        ],
        session_id=session_id,
        user_id=user_id,
    )
    usecase = CapturingUseCase(
        GetRuntimeHistorySettledResult(
            history=RuntimeHistorySettled(
                status=RuntimeHistorySettledStatus.SETTLED,
                session_id=session_id,
                revision=2,
                settlement_generation=1,
                selection=SelectedLeaf(kind=SelectedLeafRuntimeSelectionKind.SELECTED_LEAF, message_id=message_id),
                messages=(message,),
                workflow_history=(),
            ),
            media_part_metadata={
                media_asset_id: MediaAssetPartMetadata(filename="speech.wav", original_size_bytes=None)
            },
        )
    )

    result = await get_runtime_history(
        session_id=session_id,
        current_user=User(id=user_id, username="runtime-user"),
        usecase=usecase,  # pyright: ignore[reportArgumentType]  # test double stands in for the concrete use case
    )

    assert isinstance(result, RuntimeHistorySettledResponse)
    dumped_part = result.messages[0].parts[0].model_dump(mode="json")
    assert dumped_part["filename"] == "speech.wav"
    assert dumped_part["original_size_bytes"] is None
    assert dumped_part["display_url"] == f"/api/media/assets/{media_asset_id}/content?representation=display"
    assert dumped_part["full_url"] == f"/api/media/assets/{media_asset_id}/content?representation=full"
    assert dumped_part["download_url"] == f"/api/media/assets/{media_asset_id}/content?representation=download"


@pytest.mark.asyncio
async def test_runtime_history_endpoint_returns_unsettled_result_unconverted() -> None:
    """The settled-only conversion path (_build_settled_response) must not run for an unsettled result."""
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    usecase = CapturingUseCase(
        RuntimeHistoryUnsettled(
            status=RuntimeHistoryUnsettledStatus.UNSETTLED,
            session_id=session_id,
            retry_deadline_utc=datetime.now(UTC),
            minimum_retry_after_ms=0,
        )
    )

    result = await get_runtime_history(
        session_id=session_id,
        current_user=User(id=user_id, username="runtime-user"),
        usecase=usecase,  # pyright: ignore[reportArgumentType]  # test double stands in for the concrete use case
    )

    assert result is usecase.result


@pytest.mark.asyncio
async def test_runtime_history_probe_endpoint_binds_authenticated_user_to_usecase_request() -> None:
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    usecase = CapturingUseCase(
        RuntimeHistoryUnsettled(
            status=RuntimeHistoryUnsettledStatus.UNSETTLED,
            session_id=session_id,
            retry_deadline_utc=datetime.now(UTC),
            minimum_retry_after_ms=0,
        )
    )

    result = await probe_runtime_history(
        session_id=session_id,
        current_user=User(id=user_id, username="runtime-user"),
        usecase=usecase,  # pyright: ignore[reportArgumentType]  # test double stands in for the concrete use case
    )

    assert result is usecase.result
    assert usecase.requests[0].session_id == session_id
    assert usecase.requests[0].user_id == user_id
