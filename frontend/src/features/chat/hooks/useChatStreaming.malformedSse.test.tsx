import { act, renderHook, waitFor } from "@testing-library/react";
import { type ReactNode, useMemo, useRef, useState } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { toast } from "sonner";
import { beforeEach, describe, expect, it, type Mock, vi } from "vitest";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import { createTestMessage } from "@/features/chat/test-utils";
import {
  ChatNotificationScopeLifecycle,
  useChatNotificationScope,
} from "@/features/notifications/chatNotificationScope";
import { NotificationProvider, useNotificationHistory } from "@/features/notifications/NotificationProvider";
import { TempChatResetProvider, useTempChatReset } from "@/hooks/useTempChatReset";
import { buildMessageId, buildSessionId, buildSessionRevision } from "@/test/utils/semantic-type-builders";
import type { OperationError } from "@/types/errors";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { useChatOperationFailureReporter } from "../facade/useChatOperationFailureReporter";
import { useErrorLoggingEffect } from "../facade/useChatPageEffects.errorLog";
import { resetChatSaveCoordinatorForTest } from "../sessions/chatSaveCoordinator";
import { createAsyncIterable } from "../streaming/chatStream.sse";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
    dismiss: vi.fn(),
  },
}));

vi.mock("@/features/chat/streaming/chatStream", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/features/chat/streaming/chatStream")>();
  return {
    ...actual,
    createAssistantContinuationStream: vi.fn(),
    createChatStream: vi.fn(),
  };
});

const { createChatStream } = await import("@/features/chat/streaming/chatStream");

const createReadableStream = (...chunks: string[]): ReadableStream<Uint8Array> =>
  new ReadableStream({
    start(controller) {
      const encoder = new TextEncoder();
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });

const wrapperFor =
  (initialEntry = "/chat?temp=true") =>
  ({ children }: { children: ReactNode }) => (
    <NotificationProvider>
      <TempChatResetProvider>
        <MemoryRouter initialEntries={[initialEntry]}>
          <Routes>
            <Route path="/chat" element={<ChatNotificationScopeLifecycle>{children}</ChatNotificationScopeLifecycle>} />
            <Route
              path="/chat/:id"
              element={<ChatNotificationScopeLifecycle>{children}</ChatNotificationScopeLifecycle>}
            />
          </Routes>
        </MemoryRouter>
      </TempChatResetProvider>
    </NotificationProvider>
  );

const wrapper = wrapperFor();

const assistantMessageId = buildMessageId("malformed-sse-assistant");
const sessionId = buildSessionId("malformed-sse-session");

interface ScenarioSpies {
  appendActivityLog: Mock<(entry: ActivityLogEntry) => void>;
  onContentUpdate: Mock<StreamingCallbacks["onContentUpdate"]>;
  onError: Mock<StreamingCallbacks["onError"]>;
  onFinish: Mock<StreamingCallbacks["onFinish"]>;
  onRemoveMessage: Mock<StreamingCallbacks["onRemoveMessage"]>;
  onStreamFinished: Mock<NonNullable<StreamingCallbacks["onStreamFinished"]>>;
  recoverSessionRevision: Mock<NonNullable<StreamingCallbacks["recoverSessionRevision"]>>;
}

const useMalformedSseScenario = (spies: ScenarioSpies) => {
  const [error, setError] = useState<OperationError | null>(null);
  const reportChatOperationFailure = useChatOperationFailureReporter();
  const loggedErrorRef = useRef<OperationError | null>(null);
  const callbacks = useMemo<StreamingCallbacks>(
    () => ({
      onContentUpdate: spies.onContentUpdate,
      onReasoningUpdate: vi.fn(),
      onInitializeStreamBuffer: vi.fn(),
      onReasoningPartIdAssigned: vi.fn(),
      onFinish: spies.onFinish,
      onError: (nextError) => {
        spies.onError(nextError);
        setError(nextError);
      },
      onRemoveMessage: spies.onRemoveMessage,
      setIsLoading: vi.fn(),
      setStreamingMessageId: vi.fn(),
      setRegeneratingMessageId: vi.fn(),
      setMessageOperationState: vi.fn(),
      onStreamFinished: spies.onStreamFinished,
      recoverSessionRevision: spies.recoverSessionRevision,
    }),
    [spies],
  );
  const streaming = useChatStreaming(callbacks);
  const history = useNotificationHistory();
  const notificationScope = useChatNotificationScope();
  const { triggerReset } = useTempChatReset();

  useErrorLoggingEffect({
    error,
    notifyError: reportChatOperationFailure,
    appendActivityLog: spies.appendActivityLog,
    loggedErrorRef,
  });

  return { executeStream: streaming.executeStream, history, notificationScope, triggerReset };
};

describe("useChatStreaming malformed SSE production path", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
  });

  it.each([
    {
      label: "before content",
      wireChunks: ["data: {client-secret-before-content}\n\n"],
      expectedContent: "",
      expectedContentUpdates: 0,
      secretMarker: "client-secret-before-content",
    },
    {
      label: "after partial content",
      wireChunks: [
        'data: {"choices":[{"delta":{"content":"partial"}}]}\n\ndata: {client-secret-after-content}\n\ndata: {"choices":[{"delta":{"content":"later"}}]}\n\n',
      ],
      expectedContent: "partial",
      expectedContentUpdates: 1,
      secretMarker: "client-secret-after-content",
    },
    {
      label: "missing backend error type",
      wireChunks: [
        'data: {"error":{"detail":"sse-secret-missing-type","error_code":"error.chat.general","category":"chat","workflow_error_policy":null,"timestamp":"2026-01-01T00:00:00Z"}}\n\n',
      ],
      expectedContent: "",
      expectedContentUpdates: 0,
      secretMarker: "sse-secret-missing-type",
    },
    {
      label: "unknown backend error type",
      wireChunks: [
        'data: {"error":{"detail":"sse-secret-unknown-type","error_code":"error.chat.general","category":"chat","workflow_error_policy":null,"timestamp":"2026-01-01T00:00:00Z","type":"unknown"}}\n\n',
      ],
      expectedContent: "",
      expectedContentUpdates: 0,
      secretMarker: "sse-secret-unknown-type",
    },
  ])(
    "terminates $label through one safe page-level report",
    async ({ wireChunks, expectedContent, expectedContentUpdates, secretMarker }) => {
      vi.mocked(createChatStream).mockResolvedValue(createAsyncIterable(createReadableStream(...wireChunks)));
      const spies: ScenarioSpies = {
        appendActivityLog: vi.fn(),
        onContentUpdate: vi.fn(),
        onError: vi.fn(),
        onFinish: vi.fn(),
        onRemoveMessage: vi.fn(),
        onStreamFinished: vi.fn(),
        recoverSessionRevision: vi.fn().mockResolvedValue(buildSessionRevision(1)),
      };
      const { result } = renderHook(() => useMalformedSseScenario(spies), { wrapper });

      let finalState: Awaited<ReturnType<typeof result.current.executeStream>> = null;
      await act(async () => {
        finalState = await result.current.executeStream({
          sessionId,
          selectedModel: trustedWireModelId("test-model"),
          chatParams: { temperature: 0.7 },
          requestMessages: [],
          requestBuilder: {
            historyMessages: [],
            latestMessage: createTestMessage({ id: "req-builder-latest-1", role: "user", text: "test" }),
          },
          assistantMessageId,
          requestSource: { kind: "chat_input", messageId: null, mode: null },
        });
      });

      await waitFor(() => expect(result.current.history).toHaveLength(1));

      expect(spies.onContentUpdate).toHaveBeenCalledTimes(expectedContentUpdates);
      expect(spies.onError).toHaveBeenCalledTimes(1);
      expect(spies.onRemoveMessage).toHaveBeenCalledTimes(1);
      expect(spies.onRemoveMessage).toHaveBeenCalledWith(assistantMessageId);
      expect(spies.onFinish).not.toHaveBeenCalled();
      expect(spies.recoverSessionRevision).toHaveBeenCalledTimes(1);
      expect(finalState).toMatchObject({
        finalContent: expectedContent,
        streamStatus: "error",
        assistantMessagePayload: null,
      });
      expect(toast.error).toHaveBeenCalledTimes(1);
      expect(toast.error).toHaveBeenCalledWith("chat.failure.sendFailed", expect.anything());
      expect(result.current.history[0]).toMatchObject({
        kind: "operation-failure",
        source: "chat",
        message: "chat.failure.sendFailed",
      });
      expect(JSON.stringify(result.current.history[0])).not.toContain(secretMarker);
      expect(JSON.stringify(spies.onError.mock.calls)).not.toContain(secretMarker);
    },
  );

  it("keeps valid data and DONE notification-free", async () => {
    vi.mocked(createChatStream).mockResolvedValue(
      createAsyncIterable(
        createReadableStream('data: {"choices":[{"delta":{"content":"complete"}}]}\n\ndata: [DONE]\n\n'),
      ),
    );
    const spies: ScenarioSpies = {
      appendActivityLog: vi.fn(),
      onContentUpdate: vi.fn(),
      onError: vi.fn(),
      onFinish: vi.fn(),
      onRemoveMessage: vi.fn(),
      onStreamFinished: vi.fn(),
      recoverSessionRevision: vi.fn().mockResolvedValue(buildSessionRevision(1)),
    };
    const { result } = renderHook(() => useMalformedSseScenario(spies), { wrapper });

    await act(async () => {
      await result.current.executeStream({
        sessionId,
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "req-builder-latest-2", role: "user", text: "test" }),
        },
        assistantMessageId,
        requestSource: { kind: "chat_input", messageId: null, mode: null },
      });
    });

    expect(spies.onContentUpdate).toHaveBeenCalledWith(assistantMessageId, "complete");
    expect(spies.onFinish).toHaveBeenCalledTimes(1);
    expect(spies.onError).not.toHaveBeenCalled();
    expect(spies.onRemoveMessage).not.toHaveBeenCalled();
    expect(toast.error).not.toHaveBeenCalled();
    expect(result.current.history).toEqual([]);
  });

  it.each([
    { label: "temporary chat", route: "/chat?temp=true", expectedScope: "temporary" },
    { label: "saved chat", route: `/chat/${sessionId}`, expectedScope: sessionId },
  ])("reports an SSE error in the active $label scope", async ({ route, expectedScope }) => {
    vi.mocked(createChatStream).mockResolvedValue(
      createAsyncIterable(
        createReadableStream(
          'data: {"error":{"detail":"upstream-secret","context":{"api_key":"context-secret"},"debug":{"message":"debug-secret"},"error_id":"11111111-1111-4111-8111-111111111111","type":"streaming_error","error_code":"error.chat.general","category":"chat","workflow_error_policy":null,"timestamp":"2026-01-01T00:00:00Z"}}\n\n',
        ),
      ),
    );
    const spies: ScenarioSpies = {
      appendActivityLog: vi.fn(),
      onContentUpdate: vi.fn(),
      onError: vi.fn(),
      onFinish: vi.fn(),
      onRemoveMessage: vi.fn(),
      onStreamFinished: vi.fn(),
      recoverSessionRevision: vi.fn().mockResolvedValue(buildSessionRevision(1)),
    };
    const { result } = renderHook(() => useMalformedSseScenario(spies), { wrapper: wrapperFor(route) });

    await act(async () => {
      await result.current.executeStream({
        sessionId,
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "scoped-error-latest", role: "user", text: "test" }),
        },
        assistantMessageId,
        requestSource: { kind: "chat_input", messageId: null, mode: null },
      });
    });

    await waitFor(() => expect(result.current.history).toHaveLength(1));
    const activeScope = result.current.notificationScope;
    expect(activeScope).toBeDefined();
    if (expectedScope === "temporary") {
      expect(result.current.history[0]?.scope).toBe(activeScope);
      expect(String(activeScope)).not.toBe(String(sessionId));
    } else {
      expect(activeScope).toBe(expectedScope);
      expect(result.current.history[0]?.scope).toBe(expectedScope);
    }
    expect(toast.error).toHaveBeenCalledWith("chat.failure.sendFailed", expect.anything());
    expect(vi.mocked(toast.error).mock.calls[0]?.[1]?.description).toBeUndefined();
    expect(result.current.history[0]).toMatchObject({
      kind: "operation-failure",
      error: {
        code: "error.chat.general",
        errorId: "11111111-1111-4111-8111-111111111111",
      },
    });
    expect(JSON.stringify(result.current.history[0])).not.toContain("upstream-secret");
    expect(JSON.stringify(result.current.history[0])).not.toContain("context-secret");
    expect(JSON.stringify(result.current.history[0])).not.toContain("debug-secret");
  });

  it("reports a later temporary chat stream failure in the new scope after reset", async () => {
    vi.mocked(createChatStream).mockResolvedValue(
      createAsyncIterable(
        createReadableStream(
          'data: {"error":{"detail":"upstream-secret-after-reset","context":{"password":"context-secret-after-reset"},"debug":{"message":"debug-secret-after-reset"},"error_id":"11111111-1111-4111-8111-111111111111","type":"streaming_error","error_code":"error.chat.general","category":"chat","workflow_error_policy":null,"timestamp":"2026-01-01T00:00:00Z"}}\n\n',
        ),
      ),
    );
    const spies: ScenarioSpies = {
      appendActivityLog: vi.fn(),
      onContentUpdate: vi.fn(),
      onError: vi.fn(),
      onFinish: vi.fn(),
      onRemoveMessage: vi.fn(),
      onStreamFinished: vi.fn(),
      recoverSessionRevision: vi.fn().mockResolvedValue(buildSessionRevision(1)),
    };
    const { result } = renderHook(() => useMalformedSseScenario(spies), { wrapper });
    const oldScope = result.current.notificationScope;

    act(() => result.current.triggerReset());
    await waitFor(() => expect(result.current.notificationScope).not.toBe(oldScope));

    await act(async () => {
      await result.current.executeStream({
        sessionId,
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "scoped-error-after-reset", role: "user", text: "test" }),
        },
        assistantMessageId,
        requestSource: { kind: "chat_input", messageId: null, mode: null },
      });
    });

    await waitFor(() => expect(result.current.history).toHaveLength(1));
    expect(result.current.history[0]?.scope).toBe(result.current.notificationScope);
    expect(result.current.history[0]?.scope).not.toBe(oldScope);
    expect(toast.error).toHaveBeenCalledTimes(1);
    expect(JSON.stringify(result.current.history[0])).not.toContain("upstream-secret-after-reset");
    expect(JSON.stringify(result.current.history[0])).not.toContain("context-secret-after-reset");
    expect(JSON.stringify(result.current.history[0])).not.toContain("debug-secret-after-reset");
  });

  it("uses the dedicated context overflow message for the toast and history while keeping detail in history", async () => {
    vi.mocked(createChatStream).mockResolvedValue(
      createAsyncIterable(
        createReadableStream(
          'data: {"error":{"detail":"UPSTREAM-OVERFLOW-DETAIL","error_id":"22222222-2222-4222-8222-222222222222","type":"streaming_error","error_code":"error.chat.contextSizeExceeded","category":"chat","workflow_error_policy":null,"timestamp":"2026-10-05T00:00:00Z","upgrade_required":false}}\n\ndata: [DONE]\n\n',
        ),
      ),
    );
    const spies: ScenarioSpies = {
      appendActivityLog: vi.fn(),
      onContentUpdate: vi.fn(),
      onError: vi.fn(),
      onFinish: vi.fn(),
      onRemoveMessage: vi.fn(),
      onStreamFinished: vi.fn(),
      recoverSessionRevision: vi.fn(async () => buildSessionRevision(2)),
    };
    const { result } = renderHook(() => useMalformedSseScenario(spies), { wrapper });

    await act(async () => {
      await result.current.executeStream({
        sessionId,
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "overflow-toast-latest", role: "user", text: "test" }),
        },
        assistantMessageId,
        requestSource: { kind: "chat_input", messageId: null, mode: null },
      });
    });

    await waitFor(() => expect(result.current.history).toHaveLength(1));
    expect(toast.error).toHaveBeenCalledTimes(1);
    expect(toast.error).toHaveBeenCalledWith("chat.failure.contextSizeExceeded", expect.anything());
    expect(result.current.history[0]).toMatchObject({
      kind: "operation-failure",
      source: "chat",
      message: "chat.failure.contextSizeExceeded",
    });
    expect(JSON.stringify(vi.mocked(toast.error).mock.calls)).not.toContain("UPSTREAM-OVERFLOW-DETAIL");
    expect(JSON.stringify(result.current.history[0])).toContain("UPSTREAM-OVERFLOW-DETAIL");
  });

  it("keeps an overflow failure unsaved while canonical recovery is delayed", async () => {
    let resolveRecovery: ((revision: ReturnType<typeof buildSessionRevision>) => void) | undefined;
    const recovery = new Promise<ReturnType<typeof buildSessionRevision>>((resolve) => {
      resolveRecovery = resolve;
    });
    vi.mocked(createChatStream).mockResolvedValue(
      createAsyncIterable(
        createReadableStream(
          'data: {"choices":[{"delta":{"content":"partial"}}]}\n\ndata: {"error":{"detail":"stream capacity exceeded","error_id":"11111111-1111-4111-8111-111111111111","type":"streaming_error","error_code":"error.server.internalError","category":"server","workflow_error_policy":null,"timestamp":"2026-10-05T00:00:00Z","upgrade_required":false}}\n\ndata: [DONE]\n\n',
        ),
      ),
    );
    const spies: ScenarioSpies = {
      appendActivityLog: vi.fn(),
      onContentUpdate: vi.fn(),
      onError: vi.fn(),
      onFinish: vi.fn(),
      onRemoveMessage: vi.fn(),
      onStreamFinished: vi.fn(),
      recoverSessionRevision: vi.fn(() => recovery),
    };
    const { result } = renderHook(() => useMalformedSseScenario(spies), { wrapper });

    let finalState: Awaited<ReturnType<typeof result.current.executeStream>> | undefined;
    let complete = false;
    const execution = result.current
      .executeStream({
        sessionId,
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "overflow-latest", role: "user", text: "test" }),
        },
        assistantMessageId,
        requestSource: { kind: "chat_input", messageId: null, mode: null },
      })
      .then((state) => {
        finalState = state;
        complete = true;
      });

    await waitFor(() => expect(spies.recoverSessionRevision).toHaveBeenCalledTimes(1));
    expect(complete).toBe(false);
    expect(spies.onFinish).not.toHaveBeenCalled();

    await act(async () => {
      resolveRecovery?.(buildSessionRevision(2));
      await execution;
    });

    expect(finalState).toMatchObject({
      streamStatus: "error",
      finalContent: "partial",
    });
    expect(spies.onFinish).toHaveBeenCalledTimes(1);
    expect(spies.onFinish.mock.calls[0]?.[1]).not.toHaveProperty("session_revision");
    expect(spies.onFinish.mock.calls[0]?.[1]).not.toHaveProperty("evidence_by_step");
  });
});
