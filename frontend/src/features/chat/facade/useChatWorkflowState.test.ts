import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { InteractionDefinition } from "@/features/chat/automation/types";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWorkflowInteractionId } from "@/types/semantic-types.gen";
import { useChatWorkflowState } from "./useChatWorkflowState";

const notify = vi.fn();

vi.mock("@/hooks/useNotifications", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/hooks/useNotifications")>();
  return { ...actual, useNotificationActions: () => ({ notify }) };
});

vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string) =>
      key === "chat.workflow.stoppedAfterStepFailed" ? "Workflow stopped after a step failed." : key,
  }),
}));

const makeInteraction = (id: string): InteractionDefinition => ({
  interaction_id: trustedWorkflowInteractionId(id),
  interaction_kind: "selection",
  component: "button_group",
  label: id,
  options: [{ label: "A", value: "a" }],
  disabled: false,
});

const makeState = (workflowId: string, id: string) => ({
  workflow_id: buildWorkflowId(workflowId),
  interactions: [makeInteraction(id)],
});

describe("useChatWorkflowState", () => {
  it("resolves workflow notification message keys before showing toast", () => {
    const { result } = renderHook(() => useChatWorkflowState());

    act(() => {
      result.current.showWorkflowNotification({
        level: "warning",
        messageKey: "chat.workflow.stoppedAfterStepFailed",
      });
    });

    expect(notify).toHaveBeenCalledWith({
      kind: "user-message",
      level: "warning",
      source: "workflow",
      message: "Workflow stopped after a step failed.",
    });
  });

  it("does not downgrade an unknown workflow notification level into an info toast", () => {
    const { result } = renderHook(() => useChatWorkflowState());

    act(() => {
      const malformedNotification = {
        level: "debug",
        message: "must be discarded",
      };
      Reflect.apply(result.current.showWorkflowNotification, undefined, [malformedNotification]);
    });

    expect(notify).not.toHaveBeenCalled();
  });

  describe("applyStreamFinishedInteractions", () => {
    it("adds stream entries with their owner workflow id when interactions are non-empty", () => {
      const { result } = renderHook(() => useChatWorkflowState());

      act(() => {
        result.current.applyStreamFinishedInteractions([makeState(buildWorkflowId("wf-stream"), "s1")]);
      });

      expect(result.current.workflowInteractions).toEqual([makeState(buildWorkflowId("wf-stream"), "s1")]);
    });

    it("removes previous stream entries when interactions are empty", () => {
      const { result } = renderHook(() => useChatWorkflowState());

      act(() => {
        result.current.applyStreamFinishedInteractions([makeState(buildWorkflowId("wf-stream"), "s1")]);
      });
      act(() => {
        result.current.applyStreamFinishedInteractions([]);
      });

      expect(result.current.workflowInteractions).toEqual([]);
    });

    it("does not clear ui_action entries when called with empty interactions", () => {
      const { result } = renderHook(() => useChatWorkflowState());

      act(() => {
        result.current.applyUiActionInteractions(buildWorkflowId("wf-1"), [makeInteraction("u1")]);
      });
      act(() => {
        // stream_finished ran but produced no interactions; should not wipe wf-1
        result.current.applyStreamFinishedInteractions([]);
      });

      expect(result.current.workflowInteractions).toEqual([
        { workflow_id: buildWorkflowId("wf-1"), interactions: [makeInteraction("u1")] },
      ]);
    });

    it("does not clear ui_action entries when called with non-empty interactions", () => {
      const { result } = renderHook(() => useChatWorkflowState());

      act(() => {
        result.current.applyUiActionInteractions(buildWorkflowId("wf-1"), [makeInteraction("u1")]);
      });
      act(() => {
        result.current.applyStreamFinishedInteractions([makeState(buildWorkflowId("wf-stream"), "s1")]);
      });

      const ids = result.current.workflowInteractions.map((e) => e.workflow_id);
      expect(ids).toContain(buildWorkflowId("wf-1"));
      expect(ids).toContain(buildWorkflowId("wf-stream"));
    });

    it("replaces previous stream entry on subsequent call", () => {
      const { result } = renderHook(() => useChatWorkflowState());

      act(() => {
        result.current.applyStreamFinishedInteractions([makeState(buildWorkflowId("wf-stream"), "s1")]);
      });
      act(() => {
        result.current.applyStreamFinishedInteractions([makeState(buildWorkflowId("wf-stream"), "s2")]);
      });

      const entry = result.current.workflowInteractions.find((e) => e.workflow_id === buildWorkflowId("wf-stream"));
      expect(entry?.interactions).toEqual([makeInteraction("s2")]);
      expect(result.current.workflowInteractions).toHaveLength(1);
    });
  });

  describe("applySessionOpenedInteractions", () => {
    it("sets session_opened interactions", () => {
      const { result } = renderHook(() => useChatWorkflowState());

      act(() => {
        result.current.applySessionOpenedInteractions({
          interactions: [makeState("wf-session", "s1")],
          selectedWorkflowIds: [],
          debugTrace: [],
          notifications: [],
        });
      });

      expect(result.current.workflowInteractions).toEqual([makeState("wf-session", "s1")]);
    });

    it("clears interactions for a workflow that session_opened previously produced but no longer does, even if stream_finished also ran for it", () => {
      // Scenario: reply-suggestions has session_opened (manual button) + stream_finished (auto).
      // 1. session_opened runs → manual button for wf-reply
      // 2. stream_finished runs → wf-reply registered as stream-owned
      // 3. user disables manual-trigger event → session_opened re-runs with empty result
      // The manual button must be cleared even though wf-reply is stream-owned.
      const { result } = renderHook(() => useChatWorkflowState());

      act(() => {
        result.current.applySessionOpenedInteractions({
          interactions: [makeState(buildWorkflowId("wf-reply"), "manual-btn")],
          selectedWorkflowIds: [buildWorkflowId("wf-reply")],
          debugTrace: [],
          notifications: [],
        });
      });
      act(() => {
        result.current.applyStreamFinishedInteractions([makeState(buildWorkflowId("wf-reply"), "auto-suggestions")]);
      });
      act(() => {
        result.current.applySessionOpenedInteractions({
          interactions: [],
          selectedWorkflowIds: [],
          debugTrace: [],
          notifications: [],
        });
      });

      expect(result.current.workflowInteractions).toEqual([]);
    });

    it("preserves stream_finished interactions when session_opened re-runs after first auto-save", () => {
      // Regression: navigate after first auto-save changes sessionId (undefined → id) which
      // re-triggers useSessionHistoryEffect and calls queueSessionOpenedAutomation again.
      // applySessionOpenedInteractions must not overwrite reply-suggestion buttons produced by
      // the preceding stream_finished run.
      const { result } = renderHook(() => useChatWorkflowState());

      act(() => {
        result.current.applyStreamFinishedInteractions([makeState(buildWorkflowId("wf-reply"), "r1")]);
      });
      act(() => {
        // session_opened re-fires with empty result (reply-suggestions has no session_opened event)
        result.current.applySessionOpenedInteractions({
          interactions: [],
          selectedWorkflowIds: [],
          debugTrace: [],
          notifications: [],
        });
      });

      expect(result.current.workflowInteractions).toEqual([makeState(buildWorkflowId("wf-reply"), "r1")]);
    });

    it("does not preserve stream_finished interactions after clearWorkflowInteractions", () => {
      const { result } = renderHook(() => useChatWorkflowState());

      act(() => {
        result.current.applyStreamFinishedInteractions([makeState(buildWorkflowId("wf-reply"), "r1")]);
      });
      act(() => {
        result.current.clearWorkflowInteractions();
      });
      act(() => {
        result.current.applySessionOpenedInteractions({
          interactions: [],
          selectedWorkflowIds: [],
          debugTrace: [],
          notifications: [],
        });
      });

      expect(result.current.workflowInteractions).toEqual([]);
    });
  });

  describe("applyUiActionInteractions", () => {
    it("keeps current interactions when clear_on_action is false and the action returns no replacement", () => {
      const { result } = renderHook(() => useChatWorkflowState());

      act(() => {
        result.current.applyStreamFinishedInteractions([makeState(buildWorkflowId("wf-stream"), "s1")]);
      });
      act(() => {
        result.current.applyUiActionInteractions(buildWorkflowId("wf-stream"), [], false);
      });

      expect(result.current.workflowInteractions).toEqual([makeState(buildWorkflowId("wf-stream"), "s1")]);
    });

    it("clears current interactions by default when the action returns no replacement", () => {
      const { result } = renderHook(() => useChatWorkflowState());

      act(() => {
        result.current.applyStreamFinishedInteractions([makeState(buildWorkflowId("wf-stream"), "s1")]);
      });
      act(() => {
        result.current.applyUiActionInteractions(buildWorkflowId("wf-stream"), []);
      });

      expect(result.current.workflowInteractions).toEqual([
        { workflow_id: buildWorkflowId("wf-stream"), interactions: [] },
      ]);
    });
  });
});
