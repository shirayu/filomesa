import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { act } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { requireHtmlElement } from "@/test/utils/typed-test-fixtures";
import {
  trustedByteSize,
  trustedModelAnnotationKey,
  trustedModelLabelId,
  trustedProviderId,
  trustedTokenCount,
} from "@/types/semantic-types.gen";
import type { ModelCatalogViewModel } from "../hooks/useModelCatalog";
import { createDefaultModelCatalogViewModel } from "./__tests__/ModelLibraryPage.testUtils";
import { ModelLibraryLabelsTab, ModelLibraryModelsTab } from "./ModelLibraryPage";

const mockUpdatePreference = vi.fn();
const mockRefreshCatalog = vi.fn();

let mockCatalogState: {
  viewModel: ModelCatalogViewModel;
  isLoading: boolean;
  error: unknown;
  refreshCatalog: typeof mockRefreshCatalog;
};

vi.mock("@/hooks/usePageTitle", () => ({
  usePageTitle: vi.fn(),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({}),
}));

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({
    updateModelUserMetadata: mockUpdatePreference,
  }),
}));

vi.mock("emoji-picker-react", () => ({
  default: ({ onEmojiClick }: { onEmojiClick: (emojiData: { emoji: string }) => void }) => (
    <button type="button" onClick={() => onEmojiClick({ emoji: "🚀" })}>
      Pick rocket emoji
    </button>
  ),
  EmojiStyle: { NATIVE: "native" },
  Theme: { AUTO: "auto" },
}));

vi.mock("../hooks/useModelCatalog", () => ({
  useModelCatalog: () => mockCatalogState,
}));

const fastLabelId = trustedModelLabelId("ml_fast");
const brokenProviderId = trustedProviderId("broken");
const openaiProviderId = trustedProviderId("openai");

const defaultViewModel = createDefaultModelCatalogViewModel({
  fastLabelId,
  brokenProviderId,
  openaiProviderId,
  groupId: null,
});

describe("ModelLibraryPage", () => {
  beforeEach(() => {
    mockUpdatePreference.mockReset();
    mockRefreshCatalog.mockReset();
    mockCatalogState = {
      viewModel: defaultViewModel,
      isLoading: false,
      error: null,
      refreshCatalog: mockRefreshCatalog,
    };
  });

  it("renders catalog models and partial errors", () => {
    render(<ModelLibraryModelsTab />);

    expect(screen.getByRole("heading", { level: 2, name: "Models" })).toBeInTheDocument();
    expect(screen.getByText("Daily")).toBeInTheDocument();
    expect(screen.getAllByText("Use for coding").length).toBeGreaterThan(0);
    expect(screen.getByText(/broken/)).toBeInTheDocument();
    expect(screen.getAllByText("Fast").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "OpenAI" })).toHaveAttribute("href", "/providers/openai");
  });

  it("shows catalog comparison metadata in the model table", () => {
    const source = {
      ...defaultViewModel.items[0].source,
      estimated_vram_bytes: trustedByteSize(8 * 1024 * 1024 * 1024),
      file_size_bytes: trustedByteSize(6 * 1024 * 1024 * 1024),
      context_window_tokens: trustedTokenCount(32_000),
      model_family: "Llama",
      capabilities: { image_input: "supported" as const, audio_output: "unsupported" as const },
    };
    mockCatalogState = {
      ...mockCatalogState,
      viewModel: {
        ...defaultViewModel,
        items: [{ ...defaultViewModel.items[0], source }],
      },
    };

    render(<ModelLibraryModelsTab />);

    expect(screen.getByRole("columnheader", { name: "Size (VRAM / file)" })).toBeInTheDocument();
    expect(screen.getByText(/VRAM: 8 GiB/)).toBeInTheDocument();
    expect(screen.getByText(/File: 6 GiB/)).toBeInTheDocument();
    expect(screen.getByText("32,000 tokens")).toBeInTheDocument();
    expect(screen.getByText("Llama")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Image Input: Supported" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Audio Output: Unsupported" })).toBeInTheDocument();
  });

  it("keeps all model columns in an adaptive table without horizontal scrolling", () => {
    render(<ModelLibraryModelsTab />);

    const table = screen.getByRole("table");
    const container = table.closest('[data-slot="table-container"]');
    expect(container).toHaveAttribute("data-responsive-mode", "adaptive");
    expect(container).not.toHaveClass("overflow-x-auto");
    for (const columnName of [
      "Model",
      "Labels",
      "Providers",
      "Size (VRAM / file)",
      "Context window",
      "Input / output",
      "Family",
      "Annotation",
      "Actions",
    ]) {
      expect(screen.getByRole("columnheader", { name: columnName })).toBeInTheDocument();
    }
  });

  it("keeps the labels table within its page width", () => {
    render(<ModelLibraryLabelsTab />);

    const table = screen.getByRole("table");
    const container = table.closest('[data-slot="table-container"]');
    expect(container).toHaveAttribute("data-responsive-mode", "adaptive");
    expect(container).not.toHaveClass("overflow-x-auto");
  });

  it("marks models without provider appearances as orphaned", () => {
    mockCatalogState = {
      ...mockCatalogState,
      viewModel: {
        ...defaultViewModel,
        items: [
          {
            ...defaultViewModel.items[0],
            providerAppearances: [],
            providerNames: [],
            source: { ...defaultViewModel.items[0].source, provider_appearances: [] },
          },
        ],
      },
    };

    render(<ModelLibraryModelsTab />);

    expect(screen.getByRole("link", { name: "Orphan" })).toHaveAttribute("href", "/models/annotations/orphans");
  });

  it("keeps selection checkboxes and the State column out of the normal models table", () => {
    render(<ModelLibraryModelsTab />);

    expect(screen.queryByRole("columnheader", { name: "Select" })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "State" })).not.toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: "Select daily" })).not.toBeInTheDocument();
    expect(screen.queryByText("Availability")).not.toBeInTheDocument();
    expect(screen.queryByText("Runtime")).not.toBeInTheDocument();
    expect(screen.queryByText("Running first")).not.toBeInTheDocument();
    expect(screen.queryByText("Available first")).not.toBeInTheDocument();
  });

  it("shows selection controls and bulk actions only in bulk mode", async () => {
    const user = userEvent.setup();
    render(<ModelLibraryModelsTab />);

    const bulkModeSwitch = screen.getByRole("switch", { name: "Bulk label mode" });
    expect(bulkModeSwitch).not.toBeChecked();
    await user.click(bulkModeSwitch);

    expect(bulkModeSwitch).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Select all models" })).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Select daily" })).toBeInTheDocument();
    expect(screen.getByText("0 selected")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add label" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Remove label" })).toBeDisabled();

    await user.click(screen.getByText("Daily"));

    expect(screen.getByText("1 selected")).toBeInTheDocument();

    await user.click(bulkModeSwitch);

    expect(bulkModeSwitch).not.toBeChecked();
    expect(screen.queryByRole("checkbox", { name: "Select daily" })).not.toBeInTheDocument();
  });

  it("selects and deselects all models via the header checkbox", async () => {
    const user = userEvent.setup();
    render(<ModelLibraryModelsTab />);

    await user.click(screen.getByRole("switch", { name: "Bulk label mode" }));
    const selectAllCheckbox = screen.getByRole("checkbox", { name: "Select all models" });
    expect(selectAllCheckbox).not.toBeChecked();

    await user.click(selectAllCheckbox);
    expect(selectAllCheckbox).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Select daily" })).toBeChecked();
    expect(screen.getByText("1 selected")).toBeInTheDocument();

    await user.click(selectAllCheckbox);
    expect(selectAllCheckbox).not.toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Select daily" })).not.toBeChecked();
    expect(screen.getByText("0 selected")).toBeInTheDocument();
  });

  it("clears model selection when the visible filter changes", async () => {
    const user = userEvent.setup();
    render(<ModelLibraryModelsTab />);

    await user.click(screen.getByRole("switch", { name: "Bulk label mode" }));
    await user.click(screen.getByText("Daily"));
    expect(screen.getByText("1 selected")).toBeInTheDocument();

    await user.type(screen.getByPlaceholderText("Name, provider, key, notes"), "zzz");
    expect(screen.getByText("0 selected")).toBeInTheDocument();
  });

  it("saves selected model bulk label updates and exits bulk mode on success", async () => {
    const user = userEvent.setup();
    mockUpdatePreference.mockResolvedValue(undefined);
    mockRefreshCatalog.mockResolvedValue(undefined);
    render(<ModelLibraryModelsTab />);

    const bulkModeSwitch = screen.getByRole("switch", { name: "Bulk label mode" });
    await user.click(bulkModeSwitch);
    await user.click(screen.getByRole("checkbox", { name: "Select daily" }));
    const bulkLabelSelect = screen.getAllByRole("combobox").at(-1);
    expect(bulkLabelSelect).toBeDefined();
    await user.click(requireHtmlElement(bulkLabelSelect));
    await user.click(requireHtmlElement((await screen.findAllByRole("option", { name: /Fast/ })).at(-1)));
    await user.click(screen.getByRole("button", { name: "Remove label" }));

    await waitFor(() =>
      expect(mockUpdatePreference).toHaveBeenCalledWith({
        model_preferences: {
          [trustedModelAnnotationKey("mk1:daily:aaaaaaaaaaaa")]: {
            label_ids: [],
          },
        },
      }),
    );
    expect(mockRefreshCatalog).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(bulkModeSwitch).not.toBeChecked());
  });

  it("renders empty and load error states", () => {
    mockCatalogState = {
      viewModel: { ...defaultViewModel, items: [], labelDefinitions: [], labelGroupDefinitions: [], partialErrors: [] },
      isLoading: false,
      error: new Error("failed"),
      refreshCatalog: mockRefreshCatalog,
    };

    render(<ModelLibraryModelsTab />);

    expect(screen.getByText("Model library unavailable")).toBeInTheDocument();
    expect(screen.getByText("No models match the current filters.")).toBeInTheDocument();
  });

  it("edits model annotations from the library with the shared autosave fields", async () => {
    vi.useFakeTimers();
    try {
      mockUpdatePreference.mockResolvedValue(undefined);
      mockRefreshCatalog.mockResolvedValue(undefined);
      render(<ModelLibraryModelsTab />);

      fireEvent.click(screen.getByRole("button", { name: "Edit" }));

      expect(screen.queryByRole("heading", { name: "Model Annotations" })).not.toBeInTheDocument();
      fireEvent.change(screen.getByPlaceholderText("Optional display name"), {
        target: { value: "Daily web" },
      });
      fireEvent.click(screen.getByLabelText("Favorite"));
      fireEvent.click(screen.getByRole("button", { name: "Fast" }));
      fireEvent.change(screen.getByPlaceholderText("Enter notes for this model..."), {
        target: { value: "Updated from library" },
      });

      await act(async () => {
        await vi.advanceTimersByTimeAsync(600);
        await Promise.resolve();
      });

      expect(mockUpdatePreference).toHaveBeenCalledWith({
        model_preferences: {
          [defaultViewModel.items[0].canonicalModelKey]: {
            alias: "Daily web",
            notes: "Updated from library",
            label_ids: [],
            favorite: false,
          },
        },
      });
    } finally {
      vi.useRealTimers();
    }
  });
});
