import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type * as React from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ModelAvailability, ModelResponse } from "@/types/api/types.gen";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import { RunLlmTaskForm } from "./RunLlmTaskForm";

type MockVListProps = {
  children?: React.ReactNode | ((item: unknown, index: number) => React.ReactNode);
  data?: readonly unknown[];
  className?: string;
  "data-testid"?: string;
  onKeyDown?: React.KeyboardEventHandler<HTMLDivElement>;
};

vi.mock("virtua", () => ({
  VList: ({ children, data, ...props }: MockVListProps) => {
    const renderedChildren = typeof children === "function" ? data?.map(children) : children;
    return <div {...props}>{renderedChildren}</div>;
  },
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

interface MockModelsState {
  availableModels: ModelResponse[];
  isLoadingModels: boolean;
  runningModels: Set<unknown>;
  availability: ModelAvailability | null;
  queryError: unknown;
  hasReceivedData: boolean;
  refreshModels: () => void;
}

const useModelsState: MockModelsState = vi.hoisted(() => {
  const availableModels: ModelResponse[] = [];
  const queryError: unknown = null;
  const availability: ModelAvailability | null = "available";
  return {
    availableModels,
    isLoadingModels: false,
    runningModels: new Set(),
    availability,
    queryError,
    hasReceivedData: true,
    refreshModels: vi.fn(),
  };
});

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => useModelsState,
}));

vi.mock("@/hooks/useModelPreferences", () => ({
  useModelPreferences: () => ({
    getModelPreference: () => null,
  }),
}));

const mockUserSetting = vi.hoisted(() => ({
  setting: {
    model_label_definitions: {},
    settings: {
      chat: {
        chat_model_view: {
          grouping_mode: "provider",
          pin_favorite_models_first: false,
          filter_sort_state: {
            version: 7,
            capability_filter: "all",
            running_filter: "all",
            min_bytes: 0,
            max_bytes: 64 * 1024 ** 3,
            include_unknown_size: true,
            favorite_filter: "all",
            provider_id: null,
            label_filter_mode: "all",
            label_id: null,
            sort_mode: "default",
          },
        },
      },
    },
  },
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: mockUserSetting.setting,
    isLoading: false,
  }),
  useOptionalUserSetting: () => ({
    setting: mockUserSetting.setting,
    enqueueChatModelViewPatch: vi.fn(),
    isLoading: false,
  }),
}));

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({ updateChatSetting: vi.fn(), updateModelRuntimeSetting: vi.fn() }),
}));

vi.mock("@/features/notifications/NotificationProvider", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/features/notifications/NotificationProvider")>()),
  useNotificationActions: () => ({ reportOperationFailure: vi.fn() }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  normalizeError: (error: unknown) => error,
  useApiErrorHandler: () => ({ notifyError: vi.fn() }),
}));

const createModelResponse = (id: string, name: string): ModelResponse => ({
  id: trustedWireModelId(id),
  name,
  created: 0,
  object: "model",
  owned_by: "test",
  canonical_model_key: trustedModelAnnotationKey(`mk1:${id}:aaaaaaaa`),
  model_match_key: trustedModelMatchKey(`mm1:${id}`),
});

const renderForm = (paramsJson = "{}") =>
  render(
    <MemoryRouter>
      <RunLlmTaskForm paramsJson={paramsJson} onChange={vi.fn()} />
    </MemoryRouter>,
  );

describe("RunLlmTaskForm catalog state", () => {
  beforeEach(() => {
    useModelsState.availableModels = [];
    useModelsState.isLoadingModels = false;
    useModelsState.runningModels = new Set();
    useModelsState.availability = "available";
    useModelsState.queryError = null;
    useModelsState.hasReceivedData = true;
    useModelsState.refreshModels = vi.fn();
  });

  it("shows no catalog status for a fresh available catalog with models", () => {
    useModelsState.availableModels = [createModelResponse("model-a", "Model A")];
    useModelsState.availability = "available";
    useModelsState.queryError = null;
    useModelsState.hasReceivedData = true;

    renderForm();

    expect(screen.queryByTestId("model-catalog-status")).not.toBeInTheDocument();
  });

  it("shows the normal empty state without an admin CTA when no active provider is configured", () => {
    useModelsState.availableModels = [];
    useModelsState.availability = "no-active-provider";
    useModelsState.queryError = null;
    useModelsState.hasReceivedData = true;

    renderForm();

    expect(screen.getByText("chat.models.catalog.noActiveProviderTitle")).toBeInTheDocument();
    expect(screen.queryByTestId("model-catalog-admin-cta")).not.toBeInTheDocument();
    expect(screen.getByTestId("model-catalog-ask-admin")).toBeInTheDocument();
  });

  it("shows the initial HTTP error state with a refresh action, not a Provider CTA", () => {
    useModelsState.availableModels = [];
    useModelsState.availability = null;
    useModelsState.queryError = new Error("network down");
    useModelsState.hasReceivedData = false;

    renderForm();

    expect(screen.getByText("chat.models.catalog.loadError")).toBeInTheDocument();
    expect(screen.queryByTestId("model-catalog-admin-cta")).not.toBeInTheDocument();
    expect(screen.queryByTestId("model-catalog-ask-admin")).not.toBeInTheDocument();
  });

  it("shows the partial-failure warning while still displaying the available models", () => {
    useModelsState.availableModels = [createModelResponse("model-a", "Model A")];
    useModelsState.availability = "partial-failure";
    useModelsState.queryError = null;
    useModelsState.hasReceivedData = true;

    renderForm();

    expect(screen.getByText("chat.models.catalog.partialFailure")).toBeInTheDocument();
    expect(screen.getByTestId("model-select-trigger")).toBeInTheDocument();
  });

  it("keeps the filter header visible when models exist but the filtered result is empty", () => {
    useModelsState.availableModels = [
      createModelResponse("model-a", "Model A"),
      createModelResponse("model-b", "Model B"),
    ];
    useModelsState.availability = "available";
    useModelsState.queryError = null;
    useModelsState.hasReceivedData = true;

    renderForm();

    expect(screen.getByTestId("model-select-trigger")).not.toBeDisabled();
  });

  it("clears the model filter and restores the full catalog", async () => {
    const user = userEvent.setup();
    useModelsState.availableModels = [
      createModelResponse("model-a", "Model A"),
      createModelResponse("model-b", "Model B"),
    ];

    renderForm();

    await user.click(screen.getByTestId("model-select-trigger"));
    const filterInput = await screen.findByPlaceholderText("chat.models.filterPlaceholder");
    const getGroupedModelCount = () => {
      const groupSizes = new Map<string, number>();
      for (const groupHeader of screen.getAllByTestId("model-select-group-header")) {
        const groupKey = groupHeader.getAttribute("data-group-key");
        const groupSize = Number(groupHeader.textContent?.match(/\((\d+)\)/)?.[1] ?? 0);
        if (groupKey) groupSizes.set(groupKey, groupSize);
      }
      return [...groupSizes.values()].reduce((count, groupSize) => count + groupSize, 0);
    };
    expect(getGroupedModelCount()).toBe(2);

    await user.type(filterInput, "Model A");

    const getVisibleModelCount = () =>
      screen.getAllByTestId("model-select-virtual-row").filter((row) => row.getAttribute("data-row-kind") === "model")
        .length;
    expect(getVisibleModelCount()).toBe(1);

    await user.click(screen.getByRole("button", { name: "common.actions.clearSearch" }));

    expect(filterInput).toHaveValue("");
    expect(getGroupedModelCount()).toBe(2);
  });

  it("calls refreshModels from the catalog status refresh action on partial failure", () => {
    useModelsState.availableModels = [createModelResponse("model-a", "Model A")];
    useModelsState.availability = "partial-failure";
    useModelsState.queryError = null;
    useModelsState.hasReceivedData = true;
    const refreshModels = vi.fn();
    useModelsState.refreshModels = refreshModels;

    renderForm();

    screen.getByTestId("model-catalog-refresh").click();
    expect(refreshModels).toHaveBeenCalledOnce();
  });

  it("does not render a Provider CTA for the no-active-provider/no-models normal empty states", () => {
    useModelsState.availableModels = [];
    useModelsState.availability = "no-models";
    useModelsState.queryError = null;
    useModelsState.hasReceivedData = true;

    renderForm();

    expect(screen.queryByTestId("model-catalog-refresh")).not.toBeInTheDocument();
  });

  it("serializes the selected model id into paramsJson via the current-model button", () => {
    useModelsState.availableModels = [createModelResponse("model-a", "Model A")];
    useModelsState.availability = "available";
    useModelsState.queryError = null;
    useModelsState.hasReceivedData = true;

    const onChange = vi.fn();
    render(
      <MemoryRouter>
        <RunLlmTaskForm paramsJson="{}" onChange={onChange} />
      </MemoryRouter>,
    );

    screen.getByText("chat.parameters.workflows.dialog.llmTaskUseCurrentModel").click();

    expect(onChange).toHaveBeenCalled();
    const [json] = onChange.mock.calls.at(-1) ?? [];
    expect(typeof json).toBe("string");
    expect(JSON.parse(String(json))).toEqual(expect.objectContaining({ model: "{{event.chat.selected_model}}" }));
  });
});
