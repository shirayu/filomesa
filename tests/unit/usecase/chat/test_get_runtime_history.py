"""Tests for canonical runtime history reconciliation reads."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import ContentPartType, InputAudioPart
from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord, SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.runtime_history_contract import (
    RuntimeHistoryProbeSettled,
    RuntimeHistoryProbeUnsettled,
    RuntimeHistoryUnsettled,
    SelectedLeaf,
)
from filomesa.usecase.chat.get_runtime_history import (
    GetRuntimeHistoryRequest,
    GetRuntimeHistorySettledResult,
    GetRuntimeHistoryUseCase,
    ProbeRuntimeHistoryUseCase,
    _unsettled,
)
from tests.factories import (
    make_action_fence,
    make_session_revision,
    make_settlement_generation,
)
from tests.unit.stubs.durable_action_repository import StubDurableActionRepository
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.export._export_temporary_chat_helpers import make_audio_asset


async def _seed_session(
    uow: StubUnitOfWork,
    *,
    revision: int = 2,
) -> tuple[uuid.UUID, uuid.UUID]:
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    await uow.chat_session_command.create_session(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="Runtime history",
            revision=revision,
        )
    )
    return session_id, user_id


def _durable(uow: StubUnitOfWork) -> StubDurableActionRepository:
    return uow.durable_action


@pytest.mark.asyncio
async def test_returns_settled_payload_only_for_matching_leaf_snapshot() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    root_id = uuid.uuid4()
    leaf_id = uuid.uuid4()
    root = make_text_message(
        MessageRole.USER,
        "root",
        message_id=root_id,
        session_id=session_id,
        user_id=user_id,
    )
    leaf = make_text_message(
        MessageRole.ASSISTANT,
        "leaf",
        message_id=leaf_id,
        session_id=session_id,
        user_id=user_id,
    )
    leaf.parent_chat_message_id = root_id
    await uow.chat_message_command.add_session_message(session_id, root)
    await uow.chat_message_command.add_session_message(session_id, leaf)
    _durable(uow).settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(3),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=leaf_id,
        settled_action_id=None,
        updated_at=datetime.now(UTC),
    )

    result = await GetRuntimeHistoryUseCase(uow).execute(
        GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id)
    )

    assert isinstance(result, GetRuntimeHistorySettledResult)
    settled = result.history
    assert settled.revision == 2
    assert settled.settlement_generation == 3
    assert isinstance(settled.selection, SelectedLeaf)
    assert settled.selection.message_id == leaf_id
    assert [message.id for message in settled.messages] == [root_id, leaf_id]
    assert settled.action_settlement is None


@pytest.mark.asyncio
async def test_settled_payload_keeps_domain_messages_without_media_urls() -> None:
    """URL enrichment is a presentation concern; the use case only supplies asset-owned metadata.

    GetChatHistoryUseCase (session export) also consumes load_runtime_history_snapshot and expects raw
    ChatMessage/InputAudioPart objects, so this use case must not attach display_url/full_url/download_url
    itself. See presentation/api/runtime_history.py for where the wire response adds those URLs.
    """
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    message_id = uuid.uuid4()
    asset = make_audio_asset(user_id)
    await uow.media_asset_command.create(asset)
    media_asset_id = asset.id
    message = make_text_message(
        MessageRole.USER,
        "audio message",
        message_id=message_id,
        session_id=session_id,
        user_id=user_id,
    )
    message.parts = [
        InputAudioPart(
            type=ContentPartType.INPUT_AUDIO,
            media_asset_id=media_asset_id,
            media_type="audio/wav",
            format="wav",
        )
    ]
    await uow.chat_message_command.add_session_message(session_id, message)
    _durable(uow).settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(3),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=message_id,
        settled_action_id=None,
        updated_at=datetime.now(UTC),
    )

    result = await GetRuntimeHistoryUseCase(uow).execute(
        GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id)
    )

    assert isinstance(result, GetRuntimeHistorySettledResult)
    settled = result.history
    assert isinstance(settled.messages[0].parts[0], InputAudioPart)
    assert "display_url" not in settled.messages[0].parts[0].model_dump(mode="json")
    assert result.media_part_metadata == {
        media_asset_id: MediaAssetPartMetadata(filename="voice.wav", original_size_bytes=4)
    }


@pytest.mark.asyncio
async def test_settled_payload_fails_when_a_persisted_media_part_has_no_asset() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    message_id = uuid.uuid4()
    message = make_text_message(
        MessageRole.USER,
        "audio message",
        message_id=message_id,
        session_id=session_id,
        user_id=user_id,
    )
    message.parts = [
        InputAudioPart(
            type=ContentPartType.INPUT_AUDIO,
            media_asset_id=uuid.uuid4(),
            media_type="audio/wav",
            format="wav",
        )
    ]
    await uow.chat_message_command.add_session_message(session_id, message)
    _durable(uow).settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(3),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=message_id,
        settled_action_id=None,
        updated_at=datetime.now(UTC),
    )

    with pytest.raises(AppException) as exc_info:
        await GetRuntimeHistoryUseCase(uow).execute(GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id))

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


@pytest.mark.asyncio
async def test_unsettled_response_contains_only_db_clock_retry_fields() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow, revision=1)
    durable = _durable(uow)
    durable.db_now = datetime(2026, 7, 23, tzinfo=UTC)
    user_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.UNSETTLED,
        settled_revision=None,
        settlement_generation=make_settlement_generation(1),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=durable.db_now - timedelta(seconds=1),
    )
    action_id = uuid.uuid4()
    durable.actions[action_id] = DurableActionRecord(
        action_id=action_id,
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=SendActionTarget(
            action_kind=DurableActionKind.SEND,
            user_message_id=user_message_id,
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
        ),
        target_digest="a" * 64,
        assistant_message_id=assistant_message_id,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(2),
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=user_message_id,
        state=DurableActionState.CLAIMED,
        claim_deadline=durable.db_now + timedelta(seconds=10),
        claim_owner_id=uuid.uuid4(),
        fence=make_action_fence(7),
        lease_deadline=durable.db_now + timedelta(seconds=30),
        stop_requested_at=None,
        terminal_result=None,
        write_epoch_id=uuid.uuid4(),
    )

    result = await GetRuntimeHistoryUseCase(uow).execute(
        GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id)
    )

    assert isinstance(result, RuntimeHistoryUnsettled)
    assert result.retry_deadline_utc == durable.db_now + timedelta(seconds=30)
    assert result.minimum_retry_after_ms == 30000
    assert set(result.model_dump()) == {
        "status",
        "session_id",
        "retry_deadline_utc",
        "minimum_retry_after_ms",
    }


@pytest.mark.parametrize(
    ("delta", "expected_delay_ms"),
    [
        (timedelta(milliseconds=-1), 0),
        (timedelta(0), 0),
        (timedelta(milliseconds=7), 7),
        (timedelta(microseconds=1), 1),
        (timedelta(milliseconds=1, microseconds=1), 2),
    ],
)
def test_unsettled_retry_delay_uses_non_negative_ceiling(
    delta: timedelta,
    expected_delay_ms: int,
) -> None:
    session_id = uuid.uuid4()
    db_now = datetime(2026, 7, 23, tzinfo=UTC)

    result = _unsettled(session_id, db_now, db_now + delta)

    assert result.minimum_retry_after_ms == expected_delay_ms


@pytest.mark.asyncio
async def test_probe_is_comparison_only_and_invalid_selection_fails_closed() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    selected_id = uuid.uuid4()
    child_id = uuid.uuid4()
    selected = make_text_message(
        MessageRole.USER,
        "not a leaf",
        message_id=selected_id,
        session_id=session_id,
        user_id=user_id,
    )
    child = make_text_message(
        MessageRole.ASSISTANT,
        "child",
        message_id=child_id,
        session_id=session_id,
        user_id=user_id,
    )
    child.parent_chat_message_id = selected_id
    await uow.chat_message_command.add_session_message(session_id, selected)
    await uow.chat_message_command.add_session_message(session_id, child)
    _durable(uow).settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(4),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=selected_id,
        settled_action_id=None,
        updated_at=datetime.now(UTC),
    )
    request = GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id)

    probe = await ProbeRuntimeHistoryUseCase(uow).execute(request)
    assert isinstance(probe, RuntimeHistoryProbeSettled)
    assert set(probe.model_dump()) == {"status", "revision", "settlement_generation"}
    with pytest.raises(AppException, match="not a leaf"):
        await GetRuntimeHistoryUseCase(uow).execute(request)


@pytest.mark.asyncio
async def test_probe_rejects_a_session_without_a_runtime_settlement() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)

    with pytest.raises(AppException, match="settlement is missing"):
        await ProbeRuntimeHistoryUseCase(uow).execute(GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id))


@pytest.mark.asyncio
async def test_probe_returns_only_retry_information_while_a_settlement_is_unsettled() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    durable = _durable(uow)
    durable.db_now = datetime(2026, 7, 30, tzinfo=UTC)
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.UNSETTLED,
        settled_revision=None,
        settlement_generation=make_settlement_generation(4),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=durable.db_now,
    )

    result = await ProbeRuntimeHistoryUseCase(uow).execute(
        GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id)
    )

    assert isinstance(result, RuntimeHistoryProbeUnsettled)
    assert result.retry_deadline_utc == durable.db_now
    assert result.minimum_retry_after_ms == 0
    assert set(result.model_dump()) == {"status", "retry_deadline_utc", "minimum_retry_after_ms"}


@pytest.mark.asyncio
async def test_snapshot_rejects_a_session_without_a_runtime_settlement() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)

    with pytest.raises(AppException, match="settlement is missing"):
        await GetRuntimeHistoryUseCase(uow).execute(GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id))


@pytest.mark.asyncio
async def test_probe_rejects_settled_header_without_revision() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    durable = _durable(uow)
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=None,
        settlement_generation=make_settlement_generation(4),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=durable.db_now,
    )

    with pytest.raises(AppException, match="has no revision"):
        await ProbeRuntimeHistoryUseCase(uow).execute(GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id))


@pytest.mark.parametrize(
    ("active_action", "expected_deadline", "failure_message"),
    [
        (
            SimpleNamespace(state=DurableActionState.OPEN, claim_deadline=datetime(2026, 7, 30, 0, 0, 5, tzinfo=UTC)),
            datetime(2026, 7, 30, 0, 0, 5, tzinfo=UTC),
            None,
        ),
        (SimpleNamespace(state=DurableActionState.CLAIMED, lease_deadline=None), None, "has no retry deadline"),
    ],
)
@pytest.mark.asyncio
async def test_probe_uses_only_valid_active_action_retry_deadline(
    active_action: object,
    expected_deadline: datetime | None,
    failure_message: str | None,
) -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    durable = _durable(uow)
    durable.db_now = datetime(2026, 7, 30, tzinfo=UTC)
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.UNSETTLED,
        settled_revision=None,
        settlement_generation=make_settlement_generation(4),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=durable.db_now,
    )
    durable.get_active_action = AsyncMock(spec=durable.get_active_action, return_value=active_action)
    request = GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id)

    if failure_message is not None:
        with pytest.raises(AppException, match=failure_message):
            await ProbeRuntimeHistoryUseCase(uow).execute(request)
    else:
        result = await ProbeRuntimeHistoryUseCase(uow).execute(request)
        assert isinstance(result, RuntimeHistoryProbeUnsettled)
        assert result.retry_deadline_utc == expected_deadline


@pytest.mark.asyncio
async def test_snapshot_discards_payload_when_settlement_changes_during_read() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    durable = _durable(uow)
    durable.db_now = datetime(2026, 7, 30, tzinfo=UTC)
    initial = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(4),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=durable.db_now,
    )
    final = initial.model_copy(update={"settlement_generation": make_settlement_generation(5)})
    durable.get_settlement = AsyncMock(spec=durable.get_settlement, side_effect=[initial, final])

    result = await GetRuntimeHistoryUseCase(uow).execute(
        GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id)
    )

    assert isinstance(result, RuntimeHistoryUnsettled)
    assert result.retry_deadline_utc == durable.db_now
    assert result.minimum_retry_after_ms == 0
