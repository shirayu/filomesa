import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId, buildWorkflowId, buildWorkflowRunId } from "@/test/utils/semantic-type-builders";
import { createTestConfigCapture } from "@/test/utils/test-utils";
import { WORKFLOW_STEP_TRACE_STATUS } from "@/types/workflow/contracts.gen";
import {
  saveWorkflowExecutionHistoryEntry,
  useSaveWorkflowExecutionHistory,
} from "./useWorkflowExecutionHistory.persistence";

const mockUseApiMutation = vi.fn();

vi.mock("@/hooks/api/useApiMutation", () => ({
  useApiMutation: (config: unknown) => mockUseApiMutation(config),
}));

const mockAppendWorkflowExecution = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  appendWorkflowExecutionApiWorkflowsExecutionsPost: (...args: unknown[]) => mockAppendWorkflowExecution(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

const SESSION_ID = buildSessionId();
const WORKFLOW_ID = buildWorkflowId("workflow-1");
const RUN_ID = buildWorkflowRunId("run-1");

describe("saveWorkflowExecutionHistoryEntry", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("issues one append call per (workflow_id, run_id) group and returns true when all persist", async () => {
    mockAppendWorkflowExecution.mockResolvedValue({ data: { persisted: true } });

    const result = await saveWorkflowExecutionHistoryEntry({
      sessionId: SESSION_ID,
      timestamp: "2026-01-01T00:00:00.000Z",
      trace: [
        {
          workflow_id: WORKFLOW_ID,
          run_id: RUN_ID,
          trigger: "trigger.chat.stream_finished",
          event_id: "event-1",
          retriable: false,
          step_type: "step.set.var",
          status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
        },
      ],
    });

    expect(result).toBe(true);
    expect(mockAppendWorkflowExecution).toHaveBeenCalledTimes(1);
    expect(mockAppendWorkflowExecution).toHaveBeenCalledWith(
      expect.objectContaining({
        client: { name: "api-client" },
        body: expect.objectContaining({
          execution_record: expect.objectContaining({ session_id: SESSION_ID, workflow_id: WORKFLOW_ID }),
        }),
      }),
    );
  });

  it("returns false when any append call reports not persisted", async () => {
    mockAppendWorkflowExecution.mockResolvedValue({ data: { persisted: false } });

    const result = await saveWorkflowExecutionHistoryEntry({
      sessionId: SESSION_ID,
      timestamp: "2026-01-01T00:00:00.000Z",
      trace: [
        {
          workflow_id: WORKFLOW_ID,
          run_id: RUN_ID,
          trigger: "trigger.chat.stream_finished",
          event_id: "event-1",
          retriable: false,
          step_type: "step.set.var",
          status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
        },
      ],
    });

    expect(result).toBe(false);
  });

  it("propagates errors from the append call", async () => {
    const error = new Error("network error");
    mockAppendWorkflowExecution.mockRejectedValue(error);

    await expect(
      saveWorkflowExecutionHistoryEntry({
        sessionId: SESSION_ID,
        timestamp: "2026-01-01T00:00:00.000Z",
        trace: [
          {
            workflow_id: WORKFLOW_ID,
            run_id: RUN_ID,
            trigger: "trigger.chat.stream_finished",
            event_id: "event-1",
            retriable: false,
            step_type: "step.set.var",
            status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
          },
        ],
      }),
    ).rejects.toBe(error);
  });
});

describe("useSaveWorkflowExecutionHistory", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("configures the mutation with save success/failure messages", () => {
    const configCapture = createTestConfigCapture<{
      mutationFn: (variables: unknown) => Promise<unknown>;
      successMessage: string;
      failurePolicy: unknown;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);

    renderHook(() => useSaveWorkflowExecutionHistory());
    configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(
      expect.objectContaining({
        mutationFn: expect.any(Function),
        successMessage: "chat.parameters.workflows.debug.saved",
        failurePolicy: {
          kind: "report",
          source: "chat",
          operationMessage: "chat.parameters.workflows.debug.saveFailed",
          dedupeScope: "workflow-execution-history-save",
        },
      }),
    );
  });
});
