import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import {
  trustedModelAnnotationKey,
  trustedModelMatchKey,
  trustedWireModelId,
  type WorkflowId,
} from "@/types/semantic-types.gen";
import { WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import { useChatUrlSync } from "./useChatUrlSync";

const WORKFLOW_IDS = {
  enabled: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
  disabled: buildWorkflowId("00000000-0000-4000-8000-000000000002"),
  second: buildWorkflowId("00000000-0000-4000-8000-000000000003"),
  missing: "00000000-0000-4000-8000-000000000004",
} as const;

const mockSelectModel = vi.fn();
const mockMergeChatParams = vi.fn();
const mockClearChatParams = vi.fn();
const mockHandleError = vi.fn();
const createWorkflow = (id: WorkflowId, enabled: boolean): WorkflowDefinition => ({
  id,
  name: id,
  enabled,
  events: [
    {
      id: "before-stream-start",
      trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
      steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
    },
  ],
  schema_version: 4,
});

const mockSetWorkflowEnabled = vi.fn(async (workflowId: WorkflowId, enabled: boolean) =>
  createWorkflow(workflowId, enabled),
);

const createModelResponse = (id: string, name: string) => ({
  id: trustedWireModelId(id),
  name,
  created: 0,
  object: "model" as const,
  owned_by: "openai",
  canonical_model_key: trustedModelAnnotationKey(`mk1:${id}:aaaaaaaa`),
  model_match_key: trustedModelMatchKey(`mm1:${id}`),
});

let mockSessionId: string | undefined;
let mockChatUrlParams: Record<string, unknown> = {};

vi.mock("react-router", () => ({
  useParams: () => ({ id: mockSessionId }),
}));

vi.mock("@/features/chat/sessions/useChatUrlParams", () => ({
  useChatUrlParams: () => ({
    params: mockChatUrlParams,
    mergeChatParams: mockMergeChatParams,
    clearChatParams: mockClearChatParams,
  }),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError: mockHandleError,
  }),
}));

describe("useChatUrlSync", () => {
  const defaultOptions = {
    availableModels: [createModelResponse("gpt-3.5-turbo", "GPT-3.5 Turbo"), createModelResponse("gpt-4", "GPT-4")],
    isLoadingModels: false,
    selectedModel: trustedWireModelId("gpt-3.5-turbo"),
    selectModel: mockSelectModel,
    defaultModel: null,
    workflows: [createWorkflow(WORKFLOW_IDS.enabled, true), createWorkflow(WORKFLOW_IDS.disabled, false)],
    isLoadingWorkflows: false,
    setWorkflowEnabled: mockSetWorkflowEnabled,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    mockSessionId = undefined;
    mockChatUrlParams = {};
  });

  it("clears temp on existing session", () => {
    mockSessionId = "session-123";
    mockChatUrlParams = { temp: true };

    renderHook(() => useChatUrlSync(defaultOptions));

    expect(mockClearChatParams).toHaveBeenCalledWith(["temp"]);
  });

  it("applies default_model when model is missing", () => {
    mockChatUrlParams = {};

    renderHook(() =>
      useChatUrlSync({
        ...defaultOptions,
        selectedModel: trustedWireModelId("gpt-3.5-turbo"),
        defaultModel: "gpt-4",
      }),
    );

    expect(mockSelectModel).toHaveBeenCalledWith("gpt-4", { persist: false });
    expect(mockMergeChatParams).toHaveBeenCalledWith({ model: "gpt-4" });
  });

  it("requires explicit model selection when default_model is null", () => {
    mockChatUrlParams = {};

    renderHook(() =>
      useChatUrlSync({
        ...defaultOptions,
        selectedModel: null,
        defaultModel: null,
      }),
    );

    expect(mockSelectModel).not.toHaveBeenCalled();
    expect(mockMergeChatParams).not.toHaveBeenCalledWith(expect.objectContaining({ model: expect.any(String) }));
  });

  it("applies model from URL to state", () => {
    mockChatUrlParams = { model: "gpt-4" };

    renderHook(() => useChatUrlSync(defaultOptions));

    expect(mockSelectModel).toHaveBeenCalledWith("gpt-4", { persist: false });
  });

  it("clears invalid model and reports error", () => {
    mockChatUrlParams = { model: "invalid-model" };

    renderHook(() => useChatUrlSync(defaultOptions));

    expect(mockHandleError).toHaveBeenCalled();
    expect(mockClearChatParams).toHaveBeenCalledWith(["model"]);
    expect(mockSelectModel).not.toHaveBeenCalled();
  });

  it("applies an explicit model for an existing session", () => {
    mockSessionId = "session-123";
    mockChatUrlParams = { model: "gpt-4" };

    renderHook(() => useChatUrlSync(defaultOptions));

    expect(mockSelectModel).toHaveBeenCalledWith("gpt-4", { persist: false });
  });

  it("does not infer a model for an existing session when the URL is unqualified", () => {
    mockSessionId = "session-123";
    mockChatUrlParams = {};

    renderHook(() => useChatUrlSync(defaultOptions));

    expect(mockSelectModel).not.toHaveBeenCalled();
    expect(mockMergeChatParams).not.toHaveBeenCalledWith(expect.objectContaining({ model: expect.any(String) }));
  });

  it("does not update enabled state when URL already matches", () => {
    mockChatUrlParams = { workflow: WORKFLOW_IDS.enabled };

    renderHook(() => useChatUrlSync(defaultOptions));

    expect(mockSetWorkflowEnabled).not.toHaveBeenCalled();
  });

  it("clears invalid workflow query", () => {
    mockChatUrlParams = { workflow: WORKFLOW_IDS.missing };

    renderHook(() => useChatUrlSync(defaultOptions));

    expect(mockSetWorkflowEnabled).not.toHaveBeenCalled();
    expect(mockClearChatParams).toHaveBeenCalledWith(["workflow"]);
  });

  it("enables disabled workflow when URL specifies it", async () => {
    mockChatUrlParams = { workflow: WORKFLOW_IDS.disabled };

    await act(async () => {
      renderHook(() => useChatUrlSync(defaultOptions));
    });

    expect(mockSetWorkflowEnabled).toHaveBeenCalledWith(WORKFLOW_IDS.disabled, true);
    expect(mockSetWorkflowEnabled).toHaveBeenCalledWith(WORKFLOW_IDS.enabled, false);
    expect(mockMergeChatParams).not.toHaveBeenCalledWith({ workflow: WORKFLOW_IDS.enabled });
    expect(mockClearChatParams).not.toHaveBeenCalledWith(["workflow"]);
  });

  it("syncs enabled workflows to URL", () => {
    mockChatUrlParams = {};

    renderHook(() => useChatUrlSync(defaultOptions));

    expect(mockMergeChatParams).toHaveBeenCalledWith({ workflow: WORKFLOW_IDS.enabled });
  });

  it("syncs multiple enabled workflows to URL", () => {
    mockChatUrlParams = {};

    renderHook(() =>
      useChatUrlSync({
        ...defaultOptions,
        workflows: [createWorkflow(WORKFLOW_IDS.enabled, true), createWorkflow(WORKFLOW_IDS.second, true)],
      }),
    );

    expect(mockMergeChatParams).toHaveBeenCalledWith({ workflow: `${WORKFLOW_IDS.enabled},${WORKFLOW_IDS.second}` });
  });

  it("applies multiple workflow ids from URL to enabled state", async () => {
    mockChatUrlParams = { workflow: `${WORKFLOW_IDS.disabled},${WORKFLOW_IDS.enabled}` };

    await act(async () => {
      renderHook(() => useChatUrlSync(defaultOptions));
    });

    expect(mockSetWorkflowEnabled).toHaveBeenCalledWith(WORKFLOW_IDS.disabled, true);
    expect(mockSetWorkflowEnabled).not.toHaveBeenCalledWith(WORKFLOW_IDS.enabled, false);
  });

  it("removes workflow query when url points only to unknown workflow ids", () => {
    mockChatUrlParams = { workflow: WORKFLOW_IDS.enabled };

    renderHook(() =>
      useChatUrlSync({
        ...defaultOptions,
        workflows: [],
      }),
    );

    expect(mockClearChatParams).toHaveBeenCalledWith(["workflow"]);
  });

  it("keeps workflow sync pending while workflows are still loading", () => {
    mockChatUrlParams = { workflow: WORKFLOW_IDS.enabled };

    const { result } = renderHook((props: typeof defaultOptions) => useChatUrlSync(props), {
      initialProps: {
        ...defaultOptions,
        workflows: [],
        isLoadingWorkflows: true,
      },
    });

    expect(result.current.isWorkflowSyncPending).toBe(true);
    expect(mockClearChatParams).not.toHaveBeenCalledWith(["workflow"]);
  });

  it("does not sync workflow for existing session", () => {
    mockSessionId = "session-123";
    mockChatUrlParams = { workflow: WORKFLOW_IDS.enabled };

    renderHook(() =>
      useChatUrlSync({
        ...defaultOptions,
      }),
    );

    expect(mockSetWorkflowEnabled).not.toHaveBeenCalled();
    expect(mockMergeChatParams).not.toHaveBeenCalledWith({ workflow: WORKFLOW_IDS.enabled });
  });

  it("does not bounce URL while applying URL workflows to state", async () => {
    mockChatUrlParams = { workflow: WORKFLOW_IDS.disabled };

    await act(async () => {
      renderHook(() => useChatUrlSync(defaultOptions));
    });

    expect(mockSetWorkflowEnabled).toHaveBeenCalledWith(WORKFLOW_IDS.disabled, true);
    expect(mockMergeChatParams).not.toHaveBeenCalledWith({ workflow: WORKFLOW_IDS.enabled });
  });

  it("avoids infinite loop when URL workflow param matches last synced value", () => {
    mockChatUrlParams = { model: "gpt-3.5-turbo" };

    const { rerender } = renderHook((props: typeof defaultOptions) => useChatUrlSync(props), {
      initialProps: {
        ...defaultOptions,
      },
    });

    expect(mockMergeChatParams).toHaveBeenCalledWith({ workflow: WORKFLOW_IDS.enabled });
    mockMergeChatParams.mockClear();

    mockChatUrlParams = { model: "gpt-3.5-turbo", workflow: WORKFLOW_IDS.enabled };
    rerender({
      ...defaultOptions,
    });

    expect(mockMergeChatParams).not.toHaveBeenCalledWith({ workflow: WORKFLOW_IDS.enabled });
  });
});
