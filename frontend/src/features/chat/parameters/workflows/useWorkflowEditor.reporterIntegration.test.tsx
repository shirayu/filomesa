import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { toast } from "sonner";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationProvider, useNotificationHistory } from "@/features/notifications/NotificationProvider";
import i18n from "@/lib/i18n";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { CLIENT_ERROR_CODE } from "@/types/errors";
import { WORKFLOW_DEFAULTS, WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition } from "../../automation/types";
import { useWorkflowEditor } from "./useWorkflowEditor";

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

const SAMPLE_WORKFLOW: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
  name: "Reporter Integration Workflow",
  enabled: true,
  events: [
    {
      id: "before-stream-start",
      trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
      when: true,
      steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
    },
  ],
  execution_priority: WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
  on_error: "continue",
};

const UNSERIALIZABLE_WHEN_QUERY = {
  combinator: "and" as const,
  rules: [{ field: "", operator: "invalid_op_xyz", value: "x" }],
};

const wrapper = ({ children }: { children: ReactNode }) => (
  <I18nextProvider i18n={i18n}>
    <NotificationProvider>{children}</NotificationProvider>
  </I18nextProvider>
);

const useCombined = (onSave: (input: unknown) => Promise<void>) => ({
  editor: useWorkflowEditor(true, SAMPLE_WORKFLOW, null, onSave, undefined, vi.fn()),
  history: useNotificationHistory(),
});

describe("useWorkflowEditor when-expression reporter integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows the closed condition-invalid translation as the toast body on save, and keeps raw data out of history", async () => {
    const onSave = vi.fn();
    const { result } = renderHook(() => useCombined(onSave), { wrapper });

    await act(async () => {
      result.current.editor.updateVm((prev) => ({
        ...prev,
        events: prev.events.map((e) => ({ ...e, whenQuery: UNSERIALIZABLE_WHEN_QUERY })),
      }));
    });

    await act(async () => {
      await result.current.editor.handleSave();
    });

    expect(toast.error).toHaveBeenCalledWith(i18n.t(CLIENT_ERROR_CODE.WORKFLOW_CONDITION_INVALID), expect.anything());
    expect(toast.error).not.toHaveBeenCalledWith(i18n.t("chat.parameters.workflows.saveFailed"), expect.anything());
    expect(onSave).not.toHaveBeenCalled();
    expect(JSON.stringify(result.current.history[0])).not.toContain("invalid_op_xyz");
  });

  it("shows the same translation on the form-to-JSON tab switch and does not change activeTab or jsonValue", async () => {
    const { result } = renderHook(() => useCombined(vi.fn()), { wrapper });

    await act(async () => {
      result.current.editor.updateVm((prev) => ({
        ...prev,
        events: prev.events.map((e) => ({ ...e, whenQuery: UNSERIALIZABLE_WHEN_QUERY })),
      }));
    });
    const jsonValueBeforeAttempt = result.current.editor.jsonValue;

    await act(async () => {
      result.current.editor.handleTabChange("json");
    });

    expect(toast.error).toHaveBeenCalledWith(i18n.t(CLIENT_ERROR_CODE.WORKFLOW_CONDITION_INVALID), expect.anything());
    expect(result.current.editor.activeTab).toBe("form");
    expect(result.current.editor.jsonValue).toBe(jsonValueBeforeAttempt);
  });

  it("falls back to the fixed save-failed message for an unrecognized onSave failure", async () => {
    const onSave = vi.fn().mockRejectedValue(new Error("backend exploded"));
    const { result } = renderHook(() => useCombined(onSave), { wrapper });

    await act(async () => {
      await result.current.editor.handleSave();
    });

    expect(toast.error).toHaveBeenCalledWith(i18n.t("chat.parameters.workflows.saveFailed"), expect.anything());
    expect(JSON.stringify(result.current.history[0])).not.toContain("backend exploded");
  });
});
