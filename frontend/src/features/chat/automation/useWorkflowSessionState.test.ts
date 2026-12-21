import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { clearStorage } from "@/services/storage";
import { buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { WorkflowDefinition } from "./types";
import { useWorkflowSessionState } from "./useWorkflowSessionState";

const workflow: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("workflow.session.inputs"),
  name: "Translator",
  enabled: true,
  events: [],
  inputs: {
    target: {
      type: "select",
      label: "Target",
      default: "ja",
      options: [
        { value: "ja", label: "Japanese" },
        { value: "en", label: "English" },
      ],
    },
    use_history: { type: "boolean", label: "Use history", default: true },
  },
};

describe("useWorkflowSessionState", () => {
  afterEach(() => clearStorage());

  it("applies enabled and input overrides to runtime copies for only the active session", () => {
    const sessionA = createSessionChatBoundaryKey(buildSessionId("10000000-0000-4000-8000-000000000001"));
    const sessionB = createSessionChatBoundaryKey(buildSessionId("10000000-0000-4000-8000-000000000002"));
    const { result, rerender } = renderHook(({ sessionKey }) => useWorkflowSessionState(sessionKey, [workflow]), {
      initialProps: { sessionKey: sessionA },
    });

    act(() => {
      result.current.setEnabled(workflow.id, true);
      result.current.setInput(workflow.id, "target", "en");
      result.current.setInput(workflow.id, "use_history", false);
    });
    expect(result.current.runtimeWorkflows[0]).toMatchObject({
      enabled: true,
      inputs: { target: { default: "en" }, use_history: { default: false } },
    });

    rerender({ sessionKey: sessionB });
    expect(result.current.runtimeWorkflows[0]).toMatchObject({
      enabled: true,
      inputs: { target: { default: "ja" }, use_history: { default: true } },
    });
    expect(workflow).toMatchObject({ enabled: true, inputs: { target: { default: "ja" } } });
  });

  it("drops input and enabled overrides when the chat owner unmounts", () => {
    const sessionKey = createSessionChatBoundaryKey(buildSessionId("10000000-0000-4000-8000-000000000003"));
    const mounted = renderHook(() => useWorkflowSessionState(sessionKey, [workflow]));
    act(() => {
      mounted.result.current.setEnabled(workflow.id, true);
      mounted.result.current.setInput(workflow.id, "target", "en");
    });
    mounted.unmount();

    const remounted = renderHook(() => useWorkflowSessionState(sessionKey, [workflow]));
    expect(remounted.result.current.runtimeWorkflows[0]).toMatchObject({
      enabled: true,
      inputs: { target: { default: "ja" } },
    });
  });

  it("does not let a chat override re-enable a globally disabled workflow", () => {
    const disabled = { ...workflow, enabled: false };
    const { result } = renderHook(() => useWorkflowSessionState(CHAT_BOUNDARY_KEYS.new, [disabled]));
    act(() => result.current.setEnabled(workflow.id, true));
    expect(result.current.runtimeWorkflows[0]?.enabled).toBe(false);
  });
});
