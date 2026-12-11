import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createChatPageStateFixture } from "@/features/chat/facade/__tests__/chatPageStateFixture";
import { SESSION_MUTATION_AVAILABILITY } from "@/features/chat/sessions/chatSaveCoordinator";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import {
  buildMessageId,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import type { OperationError } from "@/types/errors";
import { REMOTE_PRESENTATION_PROVENANCE } from "../../../facade/remotePresentationContract";
import { useChatMessageListProps } from "./useChatMessageListProps";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

const createMessage = (overrides: Partial<Message> = {}): Message => ({
  id: buildMessageId("message-1"),
  role: "user",
  parts: [{ type: "text", text: "Hello" }],
  created_at: new Date().toISOString(),
  parent_chat_message_id: null,
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
  session_id: null,
  user_id: null,
  isStreaming: false,
  ...overrides,
});

type ChatPageStateLike = Parameters<typeof useChatMessageListProps>[0]["state"];

const createState = (
  sessionOverrides: Partial<ChatPageStateLike["session"]> = {},
  error: OperationError | null = null,
): ChatPageStateLike => {
  const state = createChatPageStateFixture();
  const baseMessages = [createMessage()];
  state.chat.data.messages = baseMessages;
  state.chat.data.allMessages = baseMessages;
  state.chat.data.chatTree = { roots: [], nodeMap: new Map() };
  state.chat.data.activeMessageId = baseMessages[0]?.id ?? null;
  state.chat.data.error = error;
  Object.assign(state.session, sessionOverrides);
  return state;
};

const createHandlers = () => ({
  handleRegenerateMessage: vi.fn(),
  handleContinueMessage: vi.fn(),
  handleEditMessage: vi.fn(),
  handleResendUserMessage: vi.fn(),
  handleDeleteMessage: vi.fn(),
  handleDeleteMessageWithSiblings: vi.fn(),
});

describe("useChatMessageListProps", () => {
  it("projects validated provider diagnostics beside a retained partial assistant", () => {
    const error: OperationError = {
      source: "api",
      message: "The selected model is currently unavailable.",
      detail: "model not found",
      context: { status_code: 404, provider_code: "model_not_found" },
      retryable: false,
    };
    const state = createState({}, error);
    const assistant = createMessage({
      role: "assistant",
      parts: [{ type: "text", text: "partial answer" }],
    });
    state.chat.data.messages = [createMessage(), assistant];
    state.chat.data.allMessages = state.chat.data.messages;

    const { result } = renderHook(() =>
      useChatMessageListProps({
        state,
        handlers: createHandlers(),
        copyMessageContent: vi.fn(),
      }),
    );

    expect(result.current.presentation?.providerFailure).toEqual({
      summary: "The selected model is currently unavailable.",
      detail: "model not found",
      context: { status_code: 404, provider_code: "model_not_found" },
    });
  });

  it("registers the message navigation opener with the message list", () => {
    const state = createState();

    const { result } = renderHook(() =>
      useChatMessageListProps({
        state,
        handlers: createHandlers(),
        copyMessageContent: vi.fn(),
      }),
    );

    expect(result.current.controllers.viewport.onMessageNavigationOpenReady).toBe(
      state.ui.registerMessageNavigationOpen,
    );
  });

  it("routes message-list jumps through the shared messageId URL contract", () => {
    const state = createState({ currentSessionId: buildSessionId("session-123"), isTempMode: false });
    const mergeChatParams = vi.fn();
    state.helpers.mergeChatParams = mergeChatParams;

    const { result } = renderHook(() =>
      useChatMessageListProps({
        state,
        handlers: createHandlers(),
        copyMessageContent: vi.fn(),
      }),
    );

    const targetMessageId = buildMessageId("message-target");
    result.current.controllers.viewport.onJumpToMessage?.(targetMessageId);

    expect(mergeChatParams).toHaveBeenCalledWith({ messageId: targetMessageId });
  });

  it("disables editing and resend actions until a session ID exists", () => {
    const state = createState({ currentSessionId: undefined, isTempMode: false });
    const handlers = createHandlers();
    const copyMessageContent = vi.fn();

    const { result } = renderHook(() =>
      useChatMessageListProps({
        state,
        handlers,
        copyMessageContent,
      }),
    );

    expect(result.current.capabilities.canEditMessages).toBe(false);
    expect(result.current.controllers.itemCommands.onResendUserMessage).toBeUndefined();
    expect(result.current.controllers.viewport.onDeleteMessage).toBeUndefined();
  });

  it("enables editing and resend actions when session ID is present", () => {
    const state = createState({ currentSessionId: buildSessionId("session-123"), isTempMode: false });
    const handlers = createHandlers();

    const { result } = renderHook(() =>
      useChatMessageListProps({
        state,
        handlers,
        copyMessageContent: vi.fn(),
      }),
    );

    expect(result.current.capabilities.canEditMessages).toBe(true);
    expect(result.current.controllers.itemCommands.onResendUserMessage).toBe(handlers.handleResendUserMessage);
  });

  it("allows editing in temp mode even without session ID", () => {
    const state = createState({ currentSessionId: undefined, isTempMode: true });
    const handlers = createHandlers();

    const { result } = renderHook(() =>
      useChatMessageListProps({
        state,
        handlers,
        copyMessageContent: vi.fn(),
      }),
    );

    expect(result.current.capabilities.canEditMessages).toBe(true);
    expect(result.current.controllers.itemCommands.onResendUserMessage).toBe(handlers.handleResendUserMessage);
    expect(result.current.controllers.viewport.onDeleteMessage).toBe(handlers.handleDeleteMessage);
  });

  it("closes persisted message controls while preserving copy and branch selection", () => {
    const state = createState({
      currentSessionId: buildSessionId("session-123"),
      isTempMode: false,
      mutationAvailability: SESSION_MUTATION_AVAILABILITY.CANONICAL_UPDATE_REQUIRED,
      mutationUnavailableReason: "chat.remoteChange.canonicalUpdateRequired",
    });
    const handlers = createHandlers();
    const copyMessageContent = vi.fn();

    const { result } = renderHook(() => useChatMessageListProps({ state, handlers, copyMessageContent }));

    expect(result.current.capabilities.canEditMessages).toBe(false);
    expect(result.current.capabilities.persistedMutationUnavailableReason).toBe(
      "chat.remoteChange.canonicalUpdateRequired",
    );
    expect(result.current.controllers.itemCommands.onCopyMessage).toBe(copyMessageContent);
    expect(result.current.controllers.itemCommands.onResendUserMessage).toBe(handlers.handleResendUserMessage);
    expect(result.current.controllers.viewport.onDeleteMessage).toBe(handlers.handleDeleteMessage);
    expect(result.current.controllers.viewport.onSelectMessage).toBe(state.chat.data.setActiveMessageId);
  });

  it("uses temp mode as the scroll boundary until the chat is persisted", () => {
    const state = createState({ currentSessionId: undefined, isTempMode: true });

    const { result } = renderHook(() =>
      useChatMessageListProps({
        state,
        handlers: createHandlers(),
        copyMessageContent: vi.fn(),
      }),
    );

    expect(result.current.conversation.scrollBoundaryKey).toBe(CHAT_BOUNDARY_KEYS.temp);
  });

  it("uses the current session ID as the scroll boundary after persistence", () => {
    const state = createState({ currentSessionId: buildSessionId("session-123"), isTempMode: false });

    const { result } = renderHook(() =>
      useChatMessageListProps({
        state,
        handlers: createHandlers(),
        copyMessageContent: vi.fn(),
      }),
    );

    expect(result.current.conversation.scrollBoundaryKey).toBe(
      createSessionChatBoundaryKey(buildSessionId("session-123")),
    );
  });

  it("passes a proven sibling target and the shared pending apply action to the message list", () => {
    const sessionId = buildSessionId("session-123");
    const targetMessageId = buildMessageId("message-1");
    const state = createState({ currentSessionId: sessionId, isTempMode: false });
    state.meta.pendingRemotePresentation.pendingSnapshot = {
      sessionId,
      identity: {
        session: sessionId,
        revision: buildSessionRevision(2),
        settlementGeneration: buildSettlementGeneration(2),
        selection: { kind: "empty" },
      },
      latestLeafId: buildMessageId("new-sibling"),
      provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
      displayHint: { kind: "sibling-added", targetMessageId },
    };

    const { result } = renderHook(() =>
      useChatMessageListProps({ state, handlers: createHandlers(), copyMessageContent: vi.fn() }),
    );

    expect(result.current.presentation?.pendingRemoteUpdate).toEqual({
      targetMessageId,
      onApply: state.session.applyPendingRemoteChange,
    });
  });

  it("does not pass a contextual message action for a generic pending update", () => {
    const sessionId = buildSessionId("session-123");
    const state = createState({ currentSessionId: sessionId, isTempMode: false });
    state.meta.pendingRemotePresentation.pendingSnapshot = {
      sessionId,
      identity: {
        session: sessionId,
        revision: buildSessionRevision(2),
        settlementGeneration: buildSettlementGeneration(2),
        selection: { kind: "empty" },
      },
      latestLeafId: buildMessageId("replacement"),
      provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
      displayHint: { kind: "generic" },
    };

    const { result } = renderHook(() =>
      useChatMessageListProps({ state, handlers: createHandlers(), copyMessageContent: vi.fn() }),
    );

    expect(result.current.presentation).toBeUndefined();
  });
});
