import { describe, expect, it, vi } from "vitest";
import { WorkflowFailError } from "@/features/chat/automation/runtime";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { buildMessageId, buildSessionId, buildUserId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { USER_MESSAGE_SUBMITTED_SOURCE_KIND } from "@/types/workflow/contracts.gen";
import type { TriggerUserMessageSubmittedInput } from "./useChatFacade.userMessageSubmitted";
import { triggerUserMessageSubmittedAutomation } from "./useChatFacade.userMessageSubmitted";

const { applyUserMessageSubmittedAutomationMock, buildUserMessageSubmittedTriggerEventMock } = vi.hoisted(() => ({
  applyUserMessageSubmittedAutomationMock: vi.fn(),
  buildUserMessageSubmittedTriggerEventMock: vi.fn(),
}));

vi.mock("@/features/chat/automation/runtime", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/features/chat/automation/runtime")>();
  return {
    ...original,
    applyUserMessageSubmittedAutomation: applyUserMessageSubmittedAutomationMock,
  };
});

vi.mock("@/features/chat/automation/events", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/features/chat/automation/events")>();
  return {
    ...original,
    buildUserMessageSubmittedTriggerEvent: buildUserMessageSubmittedTriggerEventMock,
  };
});

const makeUserMessage = (overrides?: Partial<Message>): Message => ({
  id: buildMessageId("msg-1"),
  role: "user",
  parts: [{ type: "text", text: "Hello" }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: null,
  created_at: "2024-01-01T00:00:00Z",
  isStreaming: false,
  ...overrides,
});

const fakeEvent = {
  trigger: "CHAT_USER_MESSAGE_SUBMITTED",
  event: { session_id: null, is_temp_session: false, selected_model: "model-1", message: {} },
};

const makeWorkflow = (id: string): WorkflowDefinition => ({
  schema_version: 4,
  id: buildWorkflowId(id),
  name: "workflow fixture",
  enabled: true,
  execution_priority: 1,
  on_error: "continue",
  events: [
    {
      id: "event-1",
      trigger: "trigger.chat.user_message_submitted",
      when: true,
      steps: [],
    },
  ],
});

describe("triggerUserMessageSubmittedAutomation", () => {
  const sessionId = buildSessionId();
  const baseInput = {
    source: { kind: USER_MESSAGE_SUBMITTED_SOURCE_KIND.CHAT_INPUT },
    selectedModel: trustedWireModelId("model-1"),
    chatParams: {},
    chatPromptConfig: null,
    isTempMode: false,
    currentSessionId: sessionId,
    setError: vi.fn(),
  } satisfies Omit<TriggerUserMessageSubmittedInput, "message">;

  beforeEach(() => {
    vi.clearAllMocks();
    buildUserMessageSubmittedTriggerEventMock.mockReturnValue(fakeEvent);
  });

  it("returns early when message role is not user", async () => {
    const message = makeUserMessage({ role: "assistant" });
    await triggerUserMessageSubmittedAutomation({ ...baseInput, message });
    expect(applyUserMessageSubmittedAutomationMock).not.toHaveBeenCalled();
  });

  it("returns early when message has no id", async () => {
    const message = makeUserMessage({ id: undefined });
    await triggerUserMessageSubmittedAutomation({ ...baseInput, message });
    expect(applyUserMessageSubmittedAutomationMock).not.toHaveBeenCalled();
  });

  it("calls onWorkflowDebug with empty workflows and returns", async () => {
    const message = makeUserMessage();
    const onWorkflowDebug = vi.fn();
    await triggerUserMessageSubmittedAutomation({
      ...baseInput,
      message,
      automationWorkflows: [],
      onWorkflowDebug,
    });
    expect(applyUserMessageSubmittedAutomationMock).not.toHaveBeenCalled();
    expect(onWorkflowDebug).toHaveBeenCalled();
  });

  it("calls onWorkflowDebug when automationWorkflows is undefined", async () => {
    const message = makeUserMessage();
    const onWorkflowDebug = vi.fn();
    await triggerUserMessageSubmittedAutomation({
      ...baseInput,
      message,
      automationWorkflows: undefined,
      onWorkflowDebug,
    });
    expect(onWorkflowDebug).toHaveBeenCalled();
  });

  it("calls applyUserMessageSubmittedAutomation and onWorkflowDebug on success", async () => {
    const message = makeUserMessage();
    const onWorkflowDebug = vi.fn();
    const onNotification = vi.fn();
    const workflow = makeWorkflow("wf-1");

    applyUserMessageSubmittedAutomationMock.mockResolvedValue({
      selectedWorkflowIds: ["wf-1"],
      debugTrace: [],
      notifications: [],
    });

    await triggerUserMessageSubmittedAutomation({
      ...baseInput,
      message,
      automationWorkflows: [workflow],
      onWorkflowDebug,
      onNotification,
    });

    expect(applyUserMessageSubmittedAutomationMock).toHaveBeenCalled();
    expect(onWorkflowDebug).toHaveBeenCalled();
    expect(onNotification).not.toHaveBeenCalled();
  });

  it("calls onNotification for each notification in result", async () => {
    const message = makeUserMessage();
    const onNotification = vi.fn();
    const workflow = makeWorkflow("wf-1");

    applyUserMessageSubmittedAutomationMock.mockResolvedValue({
      selectedWorkflowIds: ["wf-1"],
      debugTrace: [],
      notifications: [
        { kind: "NOTIFY_USER", message: "done" },
        { kind: "NOTIFY_USER", message: "ok" },
      ],
    });

    await triggerUserMessageSubmittedAutomation({
      ...baseInput,
      message,
      automationWorkflows: [workflow],
      onNotification,
    });

    expect(onNotification).toHaveBeenCalledTimes(2);
  });

  it("sets error and rethrows on WorkflowFailError", async () => {
    const message = makeUserMessage();
    const setError = vi.fn();
    const onWorkflowDebug = vi.fn();
    const workflow = makeWorkflow("wf-1");

    const failError = new WorkflowFailError("fail", [buildWorkflowId("wf-1")], []);
    applyUserMessageSubmittedAutomationMock.mockRejectedValue(failError);

    await expect(
      triggerUserMessageSubmittedAutomation({
        ...baseInput,
        message,
        automationWorkflows: [workflow],
        setError,
        onWorkflowDebug,
      }),
    ).rejects.toThrow("fail");

    expect(setError).toHaveBeenCalledWith(expect.objectContaining({ source: "workflow" }));
    expect(onWorkflowDebug).toHaveBeenCalled();
  });

  it("sets error and rethrows on unexpected error", async () => {
    const message = makeUserMessage();
    const setError = vi.fn();
    const workflow = makeWorkflow("wf-1");

    applyUserMessageSubmittedAutomationMock.mockRejectedValue(new Error("unexpected"));

    await expect(
      triggerUserMessageSubmittedAutomation({
        ...baseInput,
        message,
        automationWorkflows: [workflow],
        setError,
      }),
    ).rejects.toThrow("unexpected");

    expect(setError).toHaveBeenCalledWith(expect.objectContaining({ source: "workflow", message: "unexpected" }));
  });

  it("uses session id from currentSessionId when not in temp mode", async () => {
    const message = makeUserMessage();
    const workflow = makeWorkflow("wf-1");

    applyUserMessageSubmittedAutomationMock.mockResolvedValue({
      selectedWorkflowIds: [],
      debugTrace: [],
      notifications: [],
    });

    await triggerUserMessageSubmittedAutomation({
      ...baseInput,
      message,
      automationWorkflows: [workflow],
      isTempMode: false,
      currentSessionId: sessionId,
    });

    expect(buildUserMessageSubmittedTriggerEventMock).toHaveBeenCalledWith(
      expect.objectContaining({ sessionId, isTempSession: false }),
    );
  });

  it("passes null session id in temp mode", async () => {
    const message = makeUserMessage();
    const workflow = makeWorkflow("wf-1");

    applyUserMessageSubmittedAutomationMock.mockResolvedValue({
      selectedWorkflowIds: [],
      debugTrace: [],
      notifications: [],
    });

    await triggerUserMessageSubmittedAutomation({
      ...baseInput,
      message,
      automationWorkflows: [workflow],
      isTempMode: true,
      currentSessionId: sessionId,
    });

    expect(buildUserMessageSubmittedTriggerEventMock).toHaveBeenCalledWith(
      expect.objectContaining({ sessionId: null, isTempSession: true }),
    );
  });
});
