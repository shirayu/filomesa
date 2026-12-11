import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { ChatParams } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { useChatFacade } from "./useChatFacade";

const handleErrorSpy = vi.hoisted(() => vi.fn());

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  normalizeError: (error: unknown, defaultMessage: string) => ({
    source: "client" as const,
    message: error instanceof Error ? error.message : typeof error === "string" ? error : defaultMessage,
    retryable: false,
  }),
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: handleErrorSpy,
    extractErrorMessage: (error: unknown, defaultMessage: string): string => {
      if (error instanceof Error) {
        return error.message;
      }
      if (typeof error === "string") {
        return error;
      }
      return defaultMessage;
    },
  }),
}));

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
  },
}));

import { createChatStream } from "@/features/chat/streaming/chatStream";

describe("useChatFacade workflow fail integration", () => {
  const testQueryClient = new QueryClient();
  const defaultProps = {
    selectedModel: trustedWireModelId("gpt-3.5-turbo"),
    chatParams: { temperature: 0.7, max_tokens: 100 } satisfies ChatParams,
    chatPromptConfig: null,
    onSessionGone: vi.fn(),
    queryClient: testQueryClient,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("should not call handleError in useChatFacade itself when workflow fails (toast is handled by useChatPageEffects)", async () => {
    const failWorkflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.before_stream_start.fail.toast-dedup"),
      name: "fail toast dedup",
      enabled: true,
      execution_priority: 1,
      on_error: "fail",
      events: [
        {
          id: "before-stream-start",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [{ type: "step.unsupported" }],
        },
      ],
    };
    const { result } = renderHook(() =>
      useChatFacade({
        ...defaultProps,
        automationWorkflows: [failWorkflow],
      }),
    );

    await act(async () => {
      await result.current.sendMessage("Trigger toast dedup check");
    });

    expect(handleErrorSpy).toHaveBeenCalledTimes(0);
  });

  it("should stop send and expose UI error when workflow fails with on_error=fail", async () => {
    const failWorkflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.before_stream_start.fail.facade"),
      name: "fail in facade send",
      enabled: true,
      execution_priority: 1,
      on_error: "fail",
      events: [
        {
          id: "before-stream-start",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [{ type: "step.unsupported" }],
        },
      ],
    };
    const { result } = renderHook(() =>
      useChatFacade({
        ...defaultProps,
        automationWorkflows: [failWorkflow],
      }),
    );

    await act(async () => {
      await result.current.sendMessage("Trigger automation failure");
    });

    expect(createChatStream).not.toHaveBeenCalled();
    expect(result.current.messages).toHaveLength(1);
    expect(result.current.messages[0]).toMatchObject({
      role: "user",
      parts: [{ type: "text", text: "Trigger automation failure" }],
    });
    expect(result.current.error).not.toBeNull();
    expect(result.current.error?.message).toContain(
      `workflow '${buildWorkflowId("trigger.chat.before_stream_start.fail.facade")}' failed`,
    );
    expect(result.current.error?.message).toContain("unsupported step type");
  });

  it("should stop before assistant placeholder when user_message_submitted workflow fails", async () => {
    const failWorkflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.user_message_submitted.fail.facade"),
      name: "fail before assistant placeholder",
      enabled: true,
      execution_priority: 1,
      on_error: "fail",
      events: [
        {
          id: "user-message-submitted",
          trigger: "trigger.chat.user_message_submitted",
          when: true,
          steps: [{ type: "step.unsupported" }],
        },
      ],
    };
    const { result } = renderHook(() =>
      useChatFacade({
        ...defaultProps,
        automationWorkflows: [failWorkflow],
      }),
    );

    await act(async () => {
      await result.current.sendMessage("Trigger user message workflow failure");
    });

    expect(createChatStream).not.toHaveBeenCalled();
    expect(result.current.messages).toHaveLength(1);
    expect(result.current.messages[0]).toMatchObject({
      role: "user",
      parts: [{ type: "text", text: "Trigger user message workflow failure" }],
    });
    expect(result.current.error?.message).toContain(
      `workflow '${buildWorkflowId("trigger.chat.user_message_submitted.fail.facade")}' failed`,
    );
  });
});
