"""Tests for chat request schemas validation."""

import uuid

import pytest
from pydantic import TypeAdapter, ValidationError

from filomesa.domain.value_objects.content_part import (
    ContentPartType,
    ReasoningPart,
    TextAttachmentPart,
    TextPart,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.message_search_target import MessageSearchTarget
from filomesa.presentation.schemas.requests.chat import (
    AssistantProviderRequestPatchMessage,
    CreateChatSessionRequest,
    ProviderRequestPatchMessage,
    SaveChatMessageRequest,
    SaveImagePartRequest,
    SaveInputAudioPartRequest,
    SearchAllChatMessagesRequest,
    SearchChatMessagesRequest,
    UpdateChatSessionMessagesRequest,
    UserProviderRequestPatchMessage,
)
from filomesa.presentation.schemas.requests.durable_chat import (
    ContinueAssistantMessageRequest,
    SendChatMessageRequest,
)


class TestSearchChatMessagesRequest:
    """Test cases for SearchChatMessagesRequest validation."""

    def test_rejects_legacy_all_target(self) -> None:
        with pytest.raises(ValidationError):
            SearchChatMessagesRequest(q=["test"], target="all")  # pyright: ignore[reportArgumentType]  # Testing rejected wire value

    def test_normalize_target_valid_value(self) -> None:
        """Test that valid target values are not modified."""
        request = SearchChatMessagesRequest(q=["test"], target=MessageSearchTarget.CONTENT)

        assert request.target == MessageSearchTarget.CONTENT

    def test_normalize_target_none(self) -> None:
        """Test that None target is preserved."""
        request = SearchChatMessagesRequest(q=["test"], target=None)

        assert request.target is None


@pytest.mark.parametrize(
    "request_type",
    [
        pytest.param(SearchChatMessagesRequest, id="session-scoped"),
        pytest.param(SearchAllChatMessagesRequest, id="user-scoped"),
    ],
)
class TestSearchQueryNormalization:
    """Both search request shapes share one query-normalization contract."""

    def test_trims_surrounding_whitespace_from_each_term(
        self,
        request_type: type[SearchChatMessagesRequest] | type[SearchAllChatMessagesRequest],
    ) -> None:
        request = request_type(q=["  needle  ", "haystack\t"])

        assert request.q == ["needle", "haystack"]

    def test_drops_blank_terms_while_keeping_searchable_ones(
        self,
        request_type: type[SearchChatMessagesRequest] | type[SearchAllChatMessagesRequest],
    ) -> None:
        request = request_type(q=["needle", "   ", ""])

        assert request.q == ["needle"]

    @pytest.mark.parametrize(
        "query",
        [
            pytest.param(["   "], id="whitespace-only-term"),
            pytest.param(["", "\t", "  "], id="several-blank-terms"),
        ],
    )
    def test_rejects_a_query_with_no_searchable_term(
        self,
        request_type: type[SearchChatMessagesRequest] | type[SearchAllChatMessagesRequest],
        query: list[str],
    ) -> None:
        with pytest.raises(ValidationError) as exc_info:
            request_type(q=query)

        assert "Search query cannot be empty" in str(exc_info.value)

    def test_rejects_an_absent_query(
        self,
        request_type: type[SearchChatMessagesRequest] | type[SearchAllChatMessagesRequest],
    ) -> None:
        with pytest.raises(ValidationError):
            request_type(q=[])


class TestSaveChatMessageRequestImagePart:
    """Image parts are accepted at the API boundary with valid variants."""

    def test_accepts_image_part(self) -> None:  # lint: allow-no-assert - valid ImagePart must construct
        import uuid

        SaveChatMessageRequest(
            role=MessageRole.USER,
            parts=[
                SaveImagePartRequest(
                    type=ContentPartType.IMAGE,
                    media_type="image/jpeg",
                    media_asset_id=uuid.UUID(int=1),
                )
            ],
        )

    def test_accepts_reasoning_for_assistant(self) -> None:
        request = SaveChatMessageRequest(
            role=MessageRole.ASSISTANT,
            parts=[ReasoningPart(type=ContentPartType.REASONING, thinking="plan")],
        )
        assert isinstance(request.parts[0], ReasoningPart)

    @pytest.mark.parametrize("role", [MessageRole.USER, MessageRole.SYSTEM])
    def test_rejects_reasoning_for_non_assistant(self, role: MessageRole) -> None:
        with pytest.raises(ValidationError):
            SaveChatMessageRequest(
                role=role,
                parts=[ReasoningPart(type=ContentPartType.REASONING, thinking="plan")],
            )

    def test_rejects_unknown_part_type(self) -> None:
        """API boundary guardrail: unknown type values are rejected."""
        with pytest.raises(ValidationError):
            SaveChatMessageRequest(
                role=MessageRole.USER,
                parts=[{"type": "unknown_custom", "text": "payload"}],  # pyright: ignore[reportArgumentType]  # intentional invalid type for boundary test
            )

    def test_rejects_tool_use_type(self) -> None:
        """API boundary guardrail: tool_use is a reserved vocabulary not accepted."""
        with pytest.raises(ValidationError):
            SaveChatMessageRequest(
                role=MessageRole.USER,
                parts=[{"type": "tool_use", "id": "toolu_01", "name": "search", "input": {}}],  # pyright: ignore[reportArgumentType]  # intentional reserved type
            )

    def test_rejects_tool_result_type(self) -> None:
        """API boundary guardrail: tool_result is a reserved vocabulary not accepted."""
        with pytest.raises(ValidationError):
            SaveChatMessageRequest(
                role=MessageRole.USER,
                parts=[{"type": "tool_result", "tool_use_id": "toolu_01", "content": "ok"}],  # pyright: ignore[reportArgumentType]  # intentional reserved type
            )

    def test_rejects_image_part_without_valid_media_asset_id(self) -> None:
        """Verify that ImagePart without a valid media_asset_id is rejected."""
        with pytest.raises(ValidationError):
            SaveChatMessageRequest(
                role=MessageRole.USER,
                parts=[
                    SaveImagePartRequest(
                        type=ContentPartType.IMAGE,
                        media_type="image/jpeg",
                        media_asset_id="",  # pyright: ignore[reportArgumentType]  # intentional wrong type to test validator
                    )
                ],
            )


class TestSaveChatMessageRequestInputAudioPart:
    """Input audio parts are accepted with the per-message attachment limit."""

    def test_accepts_input_audio_part(self) -> None:
        request = SaveChatMessageRequest(
            role=MessageRole.USER,
            parts=[
                SaveInputAudioPartRequest(
                    type=ContentPartType.INPUT_AUDIO,
                    media_asset_id=uuid.UUID(int=1),
                    media_type="audio/wav",
                    format="wav",
                )
            ],
        )

        assert isinstance(request.parts[0], SaveInputAudioPartRequest)

    def test_rejects_more_than_one_input_audio_part(self) -> None:
        with pytest.raises(ValueError, match="Maximum of 1 audio attachment exceeded per message"):
            SaveChatMessageRequest(
                role=MessageRole.USER,
                parts=[
                    SaveInputAudioPartRequest(
                        type=ContentPartType.INPUT_AUDIO,
                        media_asset_id=uuid.UUID(int=index),
                        media_type="audio/wav",
                        format="wav",
                    )
                    for index in (1, 2)
                ],
            )


class TestSaveChatMessageRequestTextAttachmentPart:
    """Tests for TextAttachmentPart acceptance at the API boundary.

    Count/size limits (MediaSettings.text_attachment_*) are enforced in the
    usecase layer, not here, since Pydantic schemas cannot access DB state.
    """

    def test_accepts_text_attachment_part_for_user(self) -> None:
        request = SaveChatMessageRequest(
            role=MessageRole.USER,
            parts=[
                TextAttachmentPart(
                    id=uuid.uuid4(),
                    type=ContentPartType.TEXT_ATTACHMENT,
                    filename="notes.md",
                    text="hello world",
                )
            ],
        )
        part = request.parts[0]
        assert isinstance(part, TextAttachmentPart)
        assert part.filename == "notes.md"
        assert part.text == "hello world"

    def test_accepts_text_attachment_part_for_assistant(self) -> None:
        request = SaveChatMessageRequest(
            role=MessageRole.ASSISTANT,
            parts=[
                TextAttachmentPart(
                    id=uuid.uuid4(),
                    type=ContentPartType.TEXT_ATTACHMENT,
                    filename="notes.md",
                    text="hello world",
                )
            ],
        )
        assert isinstance(request.parts[0], TextAttachmentPart)


class TestChatSessionSaveRequestSchema:
    """Tests for split create/update save-session request shapes."""

    def test_rejects_update_empty_messages(self) -> None:
        with pytest.raises(ValidationError):
            UpdateChatSessionMessagesRequest.model_validate(
                {
                    "expected_revision": 1,
                    "messages": [],
                }
            )

    def test_rejects_update_without_expected_revision(self) -> None:
        with pytest.raises(ValidationError):
            UpdateChatSessionMessagesRequest.model_validate(
                {
                    "messages": [
                        {
                            "role": MessageRole.USER,
                            "parts": [{"type": "text", "text": "hello"}],
                        }
                    ],
                }
            )

    def test_create_shape_has_no_session_id_or_expected_revision(self) -> None:
        request = CreateChatSessionRequest.model_validate(
            {
                "session_title": None,
                "messages": [],
            }
        )

        assert request.messages == []
        assert not hasattr(request, "session_id")
        assert not hasattr(request, "expected_revision")


class TestSendChatMessageRequestSchema:
    """Tests for SendChatMessageRequest model_validator branches."""

    def test_reject_removed_provider_field_raises_on_provider_key(self) -> None:
        with pytest.raises(ValidationError, match="provider field is not supported"):
            SendChatMessageRequest.model_validate(
                {
                    "provider": "openai",
                    "model": "gpt-4",
                    "message": {"role": MessageRole.USER, "parts": []},
                }
            )

    def test_reject_removed_provider_field_non_dict_input_raises_validation_error(self) -> None:
        """Non-dict inputs hit the not-isinstance branch (returns {}) and fail required-field validation."""
        with pytest.raises(ValidationError):
            SendChatMessageRequest.model_validate("not-a-dict")


class TestProviderRequestPatchMessageSchema:
    """Tests for the role-discriminated provider-only request patch message union.

    The accepted-part vocabulary is expressed in the schema structure (per-role
    concrete subclass field types), not only by a runtime validator, so OpenAPI
    and generated frontend types match backend validation.
    """

    _adapter: TypeAdapter[UserProviderRequestPatchMessage | AssistantProviderRequestPatchMessage] = TypeAdapter(
        ProviderRequestPatchMessage
    )

    def test_accepts_assistant_reasoning_and_text_attachment_parts(self) -> None:
        request = AssistantProviderRequestPatchMessage(
            role=MessageRole.ASSISTANT,
            parts=[
                ReasoningPart(type=ContentPartType.REASONING, thinking="plan"),
                TextAttachmentPart(
                    id=uuid.uuid4(),
                    type=ContentPartType.TEXT_ATTACHMENT,
                    filename="notes.md",
                    text="context",
                ),
            ],
        )

        assert isinstance(request.parts[0], ReasoningPart)
        assert isinstance(request.parts[1], TextAttachmentPart)

    def test_rejects_non_text_like_part_for_user(self) -> None:
        with pytest.raises(ValidationError):
            UserProviderRequestPatchMessage.model_validate(
                {
                    "role": MessageRole.USER,
                    "parts": [
                        {"type": "image", "media_type": "image/png", "media_asset_id": str(uuid.uuid4())},
                    ],
                }
            )

    def test_rejects_non_text_like_part_for_assistant(self) -> None:
        with pytest.raises(ValidationError):
            AssistantProviderRequestPatchMessage.model_validate(
                {
                    "role": MessageRole.ASSISTANT,
                    "parts": [
                        {"type": "document", "media_type": "application/pdf", "media_asset_id": str(uuid.uuid4())},
                    ],
                }
            )

    def test_rejects_system_role(self) -> None:
        with pytest.raises(ValidationError):
            self._adapter.validate_python(
                {
                    "role": MessageRole.SYSTEM,
                    "parts": [{"type": "text", "text": "system"}],
                }
            )

    def test_rejects_user_reasoning_part_at_type_level(self) -> None:
        """The user-role concrete class does not include ReasoningPart in its parts union."""
        with pytest.raises(ValidationError):
            UserProviderRequestPatchMessage.model_validate(
                {
                    "role": MessageRole.USER,
                    "parts": [{"type": "reasoning", "thinking": "private"}],
                }
            )

    def test_accepts_text_part_for_user(self) -> None:
        request = UserProviderRequestPatchMessage(
            role=MessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text="provider only")],
        )

        assert isinstance(request.parts[0], TextPart)

    @pytest.mark.parametrize(
        "parts",
        [
            pytest.param([], id="empty-parts"),
            pytest.param([{"type": "text", "text": " \t\n"}], id="blank-text"),
            pytest.param(
                [{"type": "text_attachment", "filename": "notes.md", "text": " "}],
                id="blank-attachment-body",
            ),
        ],
    )
    def test_rejects_user_patch_without_meaningful_content(self, parts: list[object]) -> None:
        with pytest.raises(ValidationError):
            UserProviderRequestPatchMessage.model_validate({"role": MessageRole.USER, "parts": parts})

    def test_rejects_assistant_patch_without_meaningful_reasoning(self) -> None:
        with pytest.raises(ValidationError):
            AssistantProviderRequestPatchMessage.model_validate(
                {"role": MessageRole.ASSISTANT, "parts": [{"type": "reasoning", "thinking": " \t\n"}]}
            )

    def test_union_dispatches_by_role(self) -> None:
        user_message = self._adapter.validate_python({"role": "user", "parts": [{"type": "text", "text": "hi"}]})
        assistant_message = self._adapter.validate_python(
            {"role": "assistant", "parts": [{"type": "reasoning", "thinking": "plan"}]}
        )

        assert isinstance(user_message, UserProviderRequestPatchMessage)
        assert isinstance(assistant_message, AssistantProviderRequestPatchMessage)

    def test_union_rejects_unknown_role(self) -> None:
        with pytest.raises(ValidationError):
            self._adapter.validate_python({"role": "tool", "parts": []})

    def test_rejects_role_mismatch_on_direct_construction(self) -> None:
        """Bypassing the discriminated union with a mismatched role/class pairing still fails."""
        with pytest.raises(ValidationError, match="role must be user"):
            UserProviderRequestPatchMessage(
                role=MessageRole.ASSISTANT,
                parts=[TextPart(type=ContentPartType.TEXT, text="hi")],
            )

    def test_union_dispatches_by_role_for_already_constructed_instance(self) -> None:
        """The discriminator's non-dict branch reads .role off an existing model instance."""
        message = UserProviderRequestPatchMessage(
            role=MessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text="hi")],
        )

        result = self._adapter.validate_python(message)

        assert isinstance(result, UserProviderRequestPatchMessage)


class TestContinueAssistantMessageRequestSchema:
    """Tests for continuation request removed-field validation."""

    def test_accepts_valid_request(self) -> None:
        source_message_id = uuid.uuid4()
        assistant_message_id = uuid.uuid4()
        request = ContinueAssistantMessageRequest.model_validate(
            {
                "target": {
                    "action_kind": "continue",
                    "source_assistant_message_id": str(source_message_id),
                    "parent_message_id": None,
                    "assistant_message_id": str(assistant_message_id),
                    "delete_source": False,
                    "edited_content_digest": None,
                },
                "assistant_message_id": str(assistant_message_id),
                "expected_revision": 1,
                "model": "openai/gpt-4",
                "chat_prompt_config": None,
                "params": {},
                "provider_request_patch": {
                    "request_messages": [{"role": "user", "parts": [{"type": "text", "text": "provider only"}]}]
                },
            }
        )

        assert request.model == "openai/gpt-4"
        assert request.provider_request_patch is not None

    def test_reject_removed_provider_field_raises_on_provider_key(self) -> None:
        with pytest.raises(ValidationError, match="provider field is not supported"):
            ContinueAssistantMessageRequest.model_validate(
                {
                    "provider": "openai",
                    "model": "gpt-4",
                    "params": {},
                }
            )

    def test_reject_removed_provider_field_non_dict_input_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            ContinueAssistantMessageRequest.model_validate("not-a-dict")
