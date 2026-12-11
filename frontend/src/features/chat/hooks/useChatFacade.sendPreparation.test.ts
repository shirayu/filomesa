import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { type ChatParams, createMessageWithRole, type Message } from "@/types/chat";
import { trustedTextAttachmentFilename, trustedWireModelId } from "@/types/semantic-types.gen";
import { WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";
import { useChatFacade } from "./useChatFacade";

const {
  triggerUserMessageSubmittedAutomation,
  triggerChatHistoryReconciliation,
  createChatStream,
  processStreamChunk,
} = vi.hoisted(() => ({
  triggerUserMessageSubmittedAutomation: vi.fn(),
  triggerChatHistoryReconciliation: vi.fn(),
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: vi.fn(), extractErrorMessage: vi.fn() }),
}));
vi.mock("@/features/chat/hooks/useChatFacade.userMessageSubmitted", () => ({
  triggerUserMessageSubmittedAutomation,
}));
vi.mock("@/features/chat/sessions/chatHistoryReconciliationTrigger", () => ({
  triggerChatHistoryReconciliation,
}));
vi.mock("@/features/chat/streaming/chatStream", () => ({ createChatStream, processStreamChunk }));
vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: { getChatSessionMetadata: vi.fn().mockResolvedValue({ revision: 1 }), saveSession: vi.fn() },
}));

const deferred = <T>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((resolvePromise) => {
    resolve = resolvePromise;
  });
  return { promise, resolve };
};

describe("useChatFacade send preparation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    triggerChatHistoryReconciliation.mockResolvedValue(undefined);
    createChatStream.mockResolvedValue(
      (async function* () {
        yield { choices: [{ delta: { content: "answer" } }] };
      })(),
    );
    processStreamChunk.mockReturnValue({ content: "answer" });
  });

  it("admits once, cancels preparation, discards its optimistic graph, and admits the next persisted send", async () => {
    const preparation = deferred<void>();
    const reconciliation = deferred<void>();
    const sessionId = buildSessionId("send-preparation-session");
    seedSessionRevisionForTest(sessionId, 1);
    triggerChatHistoryReconciliation.mockImplementationOnce(() => reconciliation.promise);
    let preparationSignal: AbortSignal | undefined;
    triggerUserMessageSubmittedAutomation
      .mockImplementationOnce((input) => {
        preparationSignal = input.signal;
        return preparation.promise;
      })
      .mockResolvedValue(undefined);
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("send-preparation"),
        name: "send preparation",
        enabled: true,
        execution_priority: 100,
        on_error: "continue",
        events: [
          {
            id: "submitted",
            trigger: WORKFLOW_TRIGGER_TYPE.CHAT_USER_MESSAGE_SUBMITTED,
            enabled: true,
            when: true,
            steps: [],
          },
        ],
      },
    ];
    const { result } = renderHook(() =>
      useChatFacade({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7, max_tokens: 100 } satisfies ChatParams,
        chatPromptConfig: null,
        currentSessionId: sessionId,
        automationWorkflows: workflows,
        onSessionGone: vi.fn(),
        queryClient: new QueryClient(),
      }),
    );

    const priorMessage = { ...createMessageWithRole("saved parent", "user"), session_id: sessionId };
    const attachmentPart = {
      type: "text_attachment" as const,
      filename: trustedTextAttachmentFilename("draft.txt"),
      text: "draft attachment contents",
    };
    const restoreDraft = vi.fn();
    act(() => {
      result.current.loadMessages([priorMessage]);
      result.current.setActiveMessageId(priorMessage.id ?? null);
    });

    let firstSend!: ReturnType<typeof result.current.sendMessage>;
    let duplicateResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    act(() => {
      firstSend = result.current.sendMessage("first draft", undefined, {
        attachmentParts: [attachmentPart],
        onPreparationCanceled: restoreDraft,
      });
    });
    await act(async () => {
      duplicateResult = await result.current.sendMessage("duplicate draft");
    });

    expect(triggerUserMessageSubmittedAutomation).toHaveBeenCalledTimes(1);
    expect(preparationSignal?.aborted).toBe(false);
    expect(duplicateResult).toMatchObject({ admission: "not-requested", reason: "busy" });
    expect(result.current.isGenerationPending).toBe(true);
    expect(result.current.messages.map((message) => message.role)).toEqual(["user", "user"]);
    expect(result.current.messages[1]?.parts[1]).toBe(attachmentPart);

    await act(async () => {
      result.current.cancelSendPreparation();
      await vi.waitFor(() => expect(triggerChatHistoryReconciliation).toHaveBeenCalledTimes(1));
    });
    expect(result.current.messages).toEqual([priorMessage]);
    expect(result.current.activeMessageId).toBe(priorMessage.id);
    expect(result.current.isGenerationPending).toBe(false);
    expect(restoreDraft).toHaveBeenCalledWith("canceled");

    let nextResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      nextResult = await result.current.sendMessage("next persisted send");
    });
    expect(nextResult).toMatchObject({ admission: "admitted" });
    expect(createChatStream).toHaveBeenCalledOnce();
    const nextMessages = result.current.messages;

    reconciliation.resolve(undefined);
    let firstResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      firstResult = await firstSend;
    });
    expect(firstResult).toMatchObject({ admission: "admitted", status: "aborted", reason: "preparation-canceled" });
    expect(preparationSignal?.aborted).toBe(true);
    expect(triggerChatHistoryReconciliation).toHaveBeenCalledTimes(1);

    preparation.resolve(undefined);
    await act(async () => {
      await Promise.resolve();
    });
    expect(result.current.messages).toEqual(nextMessages);
    expect(triggerChatHistoryReconciliation).toHaveBeenCalledTimes(2);

    expect(createChatStream).toHaveBeenCalledOnce();
  });

  it("hands cancellation authority to generation when the stream call begins", async () => {
    const stream = deferred<AsyncGenerator<{ choices: [{ delta: { content: string } }] }>>();
    createChatStream.mockReturnValue(stream.promise);
    const { result } = renderHook(() =>
      useChatFacade({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7, max_tokens: 100 } satisfies ChatParams,
        chatPromptConfig: null,
        onSessionGone: vi.fn(),
        queryClient: new QueryClient(),
      }),
    );

    let sendPromise!: ReturnType<typeof result.current.sendMessage>;
    act(() => {
      sendPromise = result.current.sendMessage("handoff");
    });
    await act(async () => {
      await Promise.resolve();
    });
    expect(createChatStream).toHaveBeenCalledOnce();
    expect(result.current.cancelSendPreparation()).toBe(false);

    stream.resolve(
      (async function* () {
        yield { choices: [{ delta: { content: "answer" } }] };
      })(),
    );
    await act(async () => {
      await sendPromise;
    });
    expect(result.current.messages).toHaveLength(2);
  });

  it.each(["session departure", "unmount"] as const)(
    "cancels preparation on %s without applying late work",
    async (exitMode) => {
      const preparation = deferred<void>();
      const sessionId = buildSessionId(`send-preparation-${exitMode}`);
      const nextSessionId = buildSessionId("send-preparation-next-session");
      const queryClient = new QueryClient();
      let preparationSignal: AbortSignal | undefined;
      triggerUserMessageSubmittedAutomation.mockImplementationOnce((input) => {
        preparationSignal = input.signal;
        return preparation.promise;
      });
      const workflows: WorkflowDefinition[] = [
        {
          schema_version: 4,
          id: buildWorkflowId(`send-preparation-${exitMode}-workflow`),
          name: "send preparation",
          enabled: true,
          execution_priority: 100,
          on_error: "continue",
          events: [
            {
              id: "submitted",
              trigger: WORKFLOW_TRIGGER_TYPE.CHAT_USER_MESSAGE_SUBMITTED,
              enabled: true,
              when: true,
              steps: [],
            },
          ],
        },
      ];
      const { result, rerender, unmount } = renderHook(
        ({ activeSessionId }: { activeSessionId: ReturnType<typeof buildSessionId> }) =>
          useChatFacade({
            selectedModel: trustedWireModelId("test-model"),
            chatParams: { temperature: 0.7, max_tokens: 100 } satisfies ChatParams,
            chatPromptConfig: null,
            currentSessionId: activeSessionId,
            automationWorkflows: workflows,
            onSessionGone: vi.fn(),
            queryClient,
          }),
        { initialProps: { activeSessionId: sessionId } },
      );

      let sendPromise!: ReturnType<typeof result.current.sendMessage>;
      let nextMessage: Message | undefined;
      act(() => {
        sendPromise = result.current.sendMessage("old session draft");
      });
      expect(preparationSignal?.aborted).toBe(false);
      if (exitMode === "session departure") {
        rerender({ activeSessionId: nextSessionId });
        const newMessage = { ...createMessageWithRole("new session history", "user"), session_id: nextSessionId };
        nextMessage = newMessage;
        act(() => {
          result.current.loadMessages([newMessage]);
          result.current.setActiveMessageId(newMessage.id ?? null);
        });
      } else {
        unmount();
      }

      let resultValue: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
      await act(async () => {
        resultValue = await sendPromise;
      });
      expect(preparationSignal?.aborted).toBe(true);
      expect(resultValue).toMatchObject({ admission: "admitted", status: "aborted", reason: "preparation-canceled" });
      expect(createChatStream).not.toHaveBeenCalled();

      preparation.resolve(undefined);
      await act(async () => {
        await Promise.resolve();
      });
      expect(triggerChatHistoryReconciliation).toHaveBeenCalledWith(queryClient, sessionId, "mutation-completion");
      if (exitMode === "session departure") {
        expect(result.current.messages).toEqual([nextMessage]);
      }
    },
  );
});
