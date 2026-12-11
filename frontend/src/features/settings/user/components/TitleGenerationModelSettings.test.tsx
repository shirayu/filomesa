import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { VisualCategory } from "@/constants/visual-categories";
import { TestApplicationComposition } from "@/test/utils/applicationComposition";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import { TitleGenerationModelSettings } from "./TitleGenerationModelSettings";

const modelInventory: { models: ModelResponse[]; lockedIds: Set<string> } = vi.hoisted(() => ({
  models: [],
  lockedIds: new Set<string>(),
}));

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({
    availableModels: modelInventory.models,
    isLoadingModels: false,
    runningModels: new Set(),
  }),
}));

vi.mock("@/hooks/resources/useModelControl", () => ({
  useModelControl: () => ({
    getModelState: (modelId: string) => ({ isLocked: modelInventory.lockedIds.has(modelId) }),
  }),
}));

vi.mock("@/hooks/useModelPreferences", () => ({
  useModelPreferences: () => ({ getModelPreference: () => null }),
}));

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({ updateChatSetting: vi.fn() }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  normalizeError: (error: unknown) => error,
  useApiErrorHandler: () => ({ notifyError: vi.fn() }),
}));

const makeModel = (id: string, name: string | null): ModelResponse => ({
  id: trustedWireModelId(id),
  name,
  created: 0,
  object: "model",
  owned_by: "",
  canonical_model_key: trustedModelAnnotationKey(`mk1:${id}:aaaaaaaa`),
  model_match_key: trustedModelMatchKey(`mm1:${id}`),
  supports_model_management: true,
});

const category: VisualCategory = "chat";
const ENABLED_FIELD_KEY = "title_generation.title_generation_model_enabled";
const MODEL_FIELD_KEY = "title_generation.title_generation_model_id";

type RenderOptions = {
  enabled?: boolean;
  modelId?: string | null;
  dirtyFields?: Record<string, boolean>;
};

const renderSettings = ({ enabled = false, modelId = null, dirtyFields = {} }: RenderOptions = {}) => {
  const onEnabledChange = vi.fn();
  const onModelChange = vi.fn();
  render(
    <TestApplicationComposition>
      <TitleGenerationModelSettings
        enabled={enabled}
        modelId={modelId === null ? null : trustedWireModelId(modelId)}
        onEnabledChange={onEnabledChange}
        onModelChange={onModelChange}
        dirtyFields={dirtyFields}
        category={category}
      />
    </TestApplicationComposition>,
  );
  return { onEnabledChange, onModelChange };
};

const enabledCheckbox = () => screen.getByRole("checkbox");
const modelTrigger = () => screen.getByTestId("model-select-trigger");

describe("TitleGenerationModelSettings", () => {
  beforeEach(() => {
    modelInventory.models = [makeModel("zeta-model", "Zeta"), makeModel("alpha-model", "Alpha")];
    modelInventory.lockedIds = new Set();
  });

  it("shows the configured model on the trigger and keeps the enable checkbox usable", () => {
    renderSettings({ enabled: true, modelId: "alpha-model" });

    expect(modelTrigger()).toHaveTextContent("Alpha");
    expect(enabledCheckbox()).toBeEnabled();
    expect(enabledCheckbox()).toBeChecked();
  });

  it("shows a model id missing from the inventory as unselected", () => {
    renderSettings({ enabled: false, modelId: "removed-model" });

    expect(modelTrigger()).not.toHaveTextContent("removed-model");
    expect(modelTrigger()).not.toHaveTextContent("Alpha");
    expect(modelTrigger()).not.toHaveTextContent("Zeta");
  });

  it("disables the enable checkbox while no model is configured", () => {
    renderSettings({ modelId: null });

    expect(enabledCheckbox()).toBeDisabled();
  });

  it("reports checkbox toggles through onEnabledChange", async () => {
    const user = userEvent.setup();
    const { onEnabledChange } = renderSettings({ enabled: false, modelId: "alpha-model" });

    await user.click(enabledCheckbox());

    expect(onEnabledChange).toHaveBeenCalledExactlyOnceWith(true);
  });

  it("lists models sorted by display label and reports the chosen model", async () => {
    const user = userEvent.setup();
    const { onModelChange } = renderSettings({ modelId: null });

    await user.click(modelTrigger());
    const rows = await screen.findAllByTestId("model-select-virtual-row");
    const labels = rows.map((row) => row.textContent ?? "");
    expect(labels).toHaveLength(2);
    expect(labels[0]).toContain("Alpha");
    expect(labels[1]).toContain("Zeta");

    await user.click(within(rows[1]).getByRole("button"));

    expect(onModelChange).toHaveBeenCalledExactlyOnceWith("zeta-model");
  });

  it("marks locked models in the open list", async () => {
    const user = userEvent.setup();
    modelInventory.lockedIds = new Set(["zeta-model"]);
    renderSettings({ modelId: null });

    await user.click(modelTrigger());
    const rows = await screen.findAllByTestId("model-select-virtual-row");

    expect(within(rows[0]).queryByLabelText("Model is protected from unloading")).not.toBeInTheDocument();
    expect(within(rows[1]).getByLabelText("Model is protected from unloading")).toBeInTheDocument();
  });

  it("marks only the changed fields as dirty", () => {
    renderSettings({ modelId: "alpha-model", dirtyFields: { [MODEL_FIELD_KEY]: true } });

    expect(enabledCheckbox()).not.toHaveAttribute("data-dirty");
  });

  it("marks the enable checkbox dirty when its field changed", () => {
    renderSettings({ modelId: "alpha-model", dirtyFields: { [ENABLED_FIELD_KEY]: true } });

    expect(enabledCheckbox()).toHaveAttribute("data-dirty", "true");
  });
});
