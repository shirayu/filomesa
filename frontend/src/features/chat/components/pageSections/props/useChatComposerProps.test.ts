import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createChatPageStateFixture } from "@/features/chat/facade/__tests__/chatPageStateFixture";
import { REMOTE_PRESENTATION_PROVENANCE } from "@/features/chat/facade/remotePresentationContract";
import { useChatParameterPin } from "@/features/chat/parameters/generation/useChatParameterPin";
import { SESSION_MUTATION_AVAILABILITY } from "@/features/chat/sessions/chatSaveCoordinator";
import {
  buildMessageId,
  buildModelAnnotationKey,
  buildModelMatchKey,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
  buildTokenCount,
} from "@/test/utils/semantic-type-builders";
import type { ModelCapabilities } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { TokenCount } from "@/types/semantic-types.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { useChatComposerProps } from "./useChatComposerProps";

vi.mock("@/features/chat/parameters/generation/useChatParameterPin", () => ({
  useChatParameterPin: vi.fn(),
}));

const mockedUseChatParameterPin = vi.mocked(useChatParameterPin);

type ChatPageStateLike = Parameters<typeof useChatComposerProps>[0]["state"];
type ChatPageHandlersLike = Parameters<typeof useChatComposerProps>[0]["handlers"];

type MockModelSpec = {
  id: string;
  capabilities?: ModelCapabilities;
  context_window_tokens?: TokenCount;
  context_window_source?: "configured" | "provider_reported";
};

const createMockState = (selectedModel: string, availableModels: MockModelSpec[]): ChatPageStateLike => {
  const state = createChatPageStateFixture();
  state.models.selectedModel = trustedWireModelId(selectedModel);
  state.models.availableModels = availableModels.map((model) => ({
    ...state.models.availableModels[0]!,
    id: trustedWireModelId(model.id),
    canonical_model_key: buildModelAnnotationKey(model.id),
    model_match_key: buildModelMatchKey(model.id),
    capabilities: model.capabilities,
    context_window_tokens: model.context_window_tokens,
    context_window_source: model.context_window_source,
  }));
  state.models.sortedModels = state.models.availableModels;
  state.chat.actions.stopMessage = vi.fn();
  return state;
};

const mockHandlers: ChatPageHandlersLike = {
  handleSendMessage: vi.fn(),
  handleCancelSendPreparation: vi.fn(),
  handleRoleChange: vi.fn(),
};

const assistantMessage = (overrides: Partial<Message>): Message => ({
  id: buildMessageId("fixture-message"),
  role: "assistant",
  parts: [],
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2026-08-16T00:00:00.000Z",
  ...overrides,
});

describe("useChatComposerProps", () => {
  beforeEach(() => {
    mockedUseChatParameterPin.mockReturnValue(vi.fn().mockResolvedValue(undefined));
  });

  it("passes the saved pinned parameter order and generation parameter state through to authoring", () => {
    const state = createMockState("vision-model", [{ id: "vision-model", capabilities: { image_input: "supported" } }]);
    state.meta.setting = {
      ...state.meta.setting,
      settings: {
        ...state.meta.setting.settings,
        chat: {
          ...state.meta.setting.settings.chat,
          chat_parameter_view: { pinned_parameters: ["temperature", "top_p"] },
        },
      },
    };

    const { result } = renderHook(() => useChatComposerProps({ state, handlers: mockHandlers }));

    expect(result.current.authoring.pinnedParameterKeys).toEqual(["temperature", "top_p"]);
    expect(result.current.authoring.generationParameters).toBe(state.params.generationParameters);
    expect(result.current.authoring.isPinSaving).toBe(false);
  });

  it("toggles a parameter pin through the chat_parameter_view setting mutation", async () => {
    const updatePinnedParameters = vi.fn().mockResolvedValue(undefined);
    mockedUseChatParameterPin.mockReturnValue(updatePinnedParameters);
    const state = createMockState("vision-model", [{ id: "vision-model", capabilities: { image_input: "supported" } }]);
    state.meta.setting = {
      ...state.meta.setting,
      settings: {
        ...state.meta.setting.settings,
        chat: { ...state.meta.setting.settings.chat, chat_parameter_view: { pinned_parameters: ["temperature"] } },
      },
    };

    const { result } = renderHook(() => useChatComposerProps({ state, handlers: mockHandlers }));

    await act(async () => {
      result.current.authoring.onToggleParameterPin?.("top_p");
    });

    expect(updatePinnedParameters).toHaveBeenCalledWith(["temperature", "top_p"], false);
  });

  it("should set imageAttachDisabled to false if selectedModel supports vision", () => {
    const state = createMockState("vision-model", [
      { id: "vision-model", capabilities: { image_input: "supported" } },
      { id: "text-model", capabilities: { image_input: "unsupported" } },
    ]);

    const { result } = renderHook(() =>
      useChatComposerProps({
        state,
        handlers: mockHandlers,
      }),
    );

    expect(result.current.authoring.imageAttachDisabled).toBe(false);
  });

  it("should set imageAttachDisabled to true if selectedModel explicitly does not support vision", () => {
    const state = createMockState("text-model", [
      { id: "vision-model", capabilities: { image_input: "supported" } },
      { id: "text-model", capabilities: { image_input: "unsupported" } },
    ]);

    const { result } = renderHook(() =>
      useChatComposerProps({
        state,
        handlers: mockHandlers,
      }),
    );

    expect(result.current.authoring.imageAttachDisabled).toBe(true);
  });

  it("should set audioAttachDisabled to true if selectedModel explicitly does not support audio input", () => {
    const state = createMockState("audio-model", [{ id: "audio-model", capabilities: { audio_input: "unsupported" } }]);

    const { result } = renderHook(() =>
      useChatComposerProps({
        state,
        handlers: mockHandlers,
      }),
    );

    expect(result.current.authoring.audioAttachDisabled).toBe(true);
  });

  it("should set imageAttachDisabled to false if selectedModel is not found in availableModels", () => {
    const state = createMockState("unknown-model", [
      { id: "vision-model", capabilities: { image_input: "supported" } },
    ]);

    const { result } = renderHook(() =>
      useChatComposerProps({
        state,
        handlers: mockHandlers,
      }),
    );

    expect(result.current.authoring.imageAttachDisabled).toBe(false);
  });

  it("should set imageAttachDisabled to false if selectedModel capability is unknown", () => {
    const state = createMockState("unknown-capability-model", [
      { id: "unknown-capability-model", capabilities: { image_input: "unknown" } },
    ]);

    const { result } = renderHook(() =>
      useChatComposerProps({
        state,
        handlers: mockHandlers,
      }),
    );

    expect(result.current.authoring.imageAttachDisabled).toBe(false);
  });

  it("passes canonical update availability to the Composer without blocking authoring inputs", () => {
    const state = createMockState("vision-model", [{ id: "vision-model", capabilities: { image_input: "supported" } }]);
    state.session.mutationAvailability = SESSION_MUTATION_AVAILABILITY.CANONICAL_UPDATE_REQUIRED;
    state.session.mutationUnavailableReason = "chat.remoteChange.canonicalUpdateRequired";

    const { result } = renderHook(() => useChatComposerProps({ state, handlers: mockHandlers }));

    expect(result.current.authoring.persistedMutationUnavailableReason).toBe(
      "chat.remoteChange.canonicalUpdateRequired",
    );
    expect(result.current.authoring.imageAttachDisabled).toBe(false);
  });

  it("passes gate-only recovery status and suppresses it when pending Apply owns a snapshot", () => {
    const sessionId = buildSessionId("composer-recovery-status");
    const state = createMockState("vision-model", [{ id: "vision-model", capabilities: { image_input: "supported" } }]);
    state.session.currentSessionId = sessionId;
    state.session.recoveryStatus = {
      state: "recovering",
      sessionId,
      triggerReason: "event",
      phase: "in-progress",
    };

    const { result, rerender } = renderHook(() => useChatComposerProps({ state, handlers: mockHandlers }));
    expect(result.current.authoring.recoveryStatus).toBe(state.session.recoveryStatus);

    state.meta.pendingRemotePresentation.pendingSnapshot = {
      sessionId,
      identity: {
        session: sessionId,
        revision: buildSessionRevision(1),
        settlementGeneration: buildSettlementGeneration(1),
        selection: { kind: "empty" },
      },
      latestLeafId: null,
      provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
      displayHint: { kind: "generic" },
    };
    rerender();
    expect(result.current.authoring.recoveryStatus).toBeNull();
  });

  it("surfaces preparation before stream loading and transfers busy state to generation", () => {
    const state = createMockState("vision-model", [{ id: "vision-model", capabilities: { image_input: "supported" } }]);
    state.chat.data.isGenerationPending = true;
    state.chat.data.isLoading = false;

    const { result, rerender } = renderHook(() => useChatComposerProps({ state, handlers: mockHandlers }));

    expect(result.current.authoring).toHaveProperty("isPreparing", true);
    expect(result.current.authoring.isLoading).toBe(false);

    state.chat.data.isLoading = true;
    rerender();

    expect(result.current.authoring).toHaveProperty("isPreparing", false);
    expect(result.current.authoring.isLoading).toBe(true);
  });

  it("derives contextUsage from the active branch, not the export-scoped allMessages set", () => {
    const state = createMockState("vision-model", [
      { id: "vision-model", context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    ]);
    const activeBranchAssistant = assistantMessage({
      generation_request: { model: trustedWireModelId("vision-model") },
      generation_result: { finish_reason: "stop", token_usage: { total_tokens: buildTokenCount(4000) } },
    });
    // A sibling branch, present only in the export-scoped allMessages set, must not be
    // treated as the active-branch usage source.
    const siblingBranchAssistant = assistantMessage({
      generation_request: { model: trustedWireModelId("vision-model") },
      generation_result: { finish_reason: "stop", token_usage: { total_tokens: buildTokenCount(999999) } },
    });
    state.chat.data.messages = [activeBranchAssistant];
    state.chat.data.allMessages = [activeBranchAssistant, siblingBranchAssistant];

    const { result } = renderHook(() => useChatComposerProps({ state, handlers: mockHandlers }));

    expect(result.current.conversation.contextUsage).toEqual({
      status: "known",
      usedTokens: 4000,
      windowTokens: 8000,
      percentage: 50,
      sourceKey: "provider_reported",
    });
    expect(result.current.conversation.messages).toBe(state.chat.data.allMessages);
  });

  it("recomputes contextUsage when generationFinalizedVersion changes even if the message array identity is unchanged", () => {
    const state = createMockState("vision-model", [
      { id: "vision-model", context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    ]);
    const activeBranchAssistant = assistantMessage({
      generation_request: { model: trustedWireModelId("vision-model") },
      generation_result: { finish_reason: "stop", token_usage: { total_tokens: buildTokenCount(4000) } },
    });
    const branchMessages = [activeBranchAssistant];
    state.chat.data.messages = branchMessages;
    state.chat.data.allMessages = branchMessages;
    state.chat.data.generationFinalizedVersion = 0;

    const { result, rerender } = renderHook(
      (s: ChatPageStateLike) => useChatComposerProps({ state: s, handlers: mockHandlers }),
      { initialProps: state },
    );
    expect(result.current.conversation.contextUsage.status).toBe("known");

    // Mutate the assistant message in place (as streaming finalization does) without
    // replacing the array identity, then bump the explicit recompute trigger.
    activeBranchAssistant.generation_result = {
      finish_reason: "stop",
      token_usage: { total_tokens: buildTokenCount(6000) },
    };
    state.chat.data.generationFinalizedVersion = 1;
    rerender(state);

    expect(result.current.conversation.contextUsage).toEqual({
      status: "known",
      usedTokens: 6000,
      windowTokens: 8000,
      percentage: 75,
      sourceKey: "provider_reported",
    });
  });
});
