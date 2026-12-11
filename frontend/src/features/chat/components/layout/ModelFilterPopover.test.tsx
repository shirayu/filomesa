import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { describe, expect, it, vi } from "vitest";
import { trustedModelLabelId, trustedProviderId } from "@/types/semantic-types.gen";
import { gibToBytes } from "@/utils/modelSelectorStorage";
import { DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE } from "@/utils/modelSelectorView";
import { ModelFilterPopover } from "./ModelFilterPopover";
import { ModelSortPopover } from "./ModelSortPopover";

const fastLabelDefinition = { label_id: trustedModelLabelId("ml_fast01"), name: "Fast", icon: "star" };

const t = (key: string) => {
  const map: Record<string, string> = {
    "chat.models.filterOptions": "Filter options",
    "chat.models.clearFilters": "Clear all",
    "chat.models.noActiveFilters": "No active filters",
    "chat.models.capabilityFilter": "Capability",
    "chat.models.capabilityAll": "Any capability",
    "chat.models.capabilityAnyShort": "ANY",
    "chat.models.reasoningEnabled": "Reasoning enabled",
    "chat.models.capability.image_input": "Image Input",
    "chat.models.capability.image_output": "Image Output",
    "chat.models.capability.audio_input": "Audio Input",
    "chat.models.capability.audio_output": "Audio Output",
    "chat.models.runningFilter": "Running state",
    "chat.models.runningAll": "Any running state",
    "chat.models.runningRunning": "Running",
    "chat.models.runningStopped": "Stopped",
    "chat.models.sizeFilter": "VRAM size",
    "chat.models.sizeMinThumb": "Minimum VRAM size",
    "chat.models.sizeMaxThumb": "Maximum VRAM size",
    "chat.models.sizeIncludeUnknown": "Include models with unknown VRAM size",
    "chat.models.sizeExcludeUnknownActive": "Excludes unknown VRAM size",
    "chat.models.providerFilter": "Provider",
    "chat.models.providerAll": "Any provider",
    "chat.models.labelFilter": "Label",
    "chat.models.labelAll": "Any label",
    "chat.models.labelAny": "Has labels",
    "chat.models.labelNone": "No labels",
    "chat.models.favoriteFilter": "Favorite",
    "chat.models.favoriteAll": "All models",
    "chat.models.favoriteOnly": "Favorites only",
    "chat.models.favoriteFilterActive": "Favorites only",
    "chat.models.filterByAttributes": "Filter by attributes",
    "chat.models.filterBySource": "Filter by source",
    "chat.models.sortOptions": "Sort options",
    "chat.models.sortMode": "Sort",
    "chat.models.sortDefault": "Default order",
    "chat.models.sortName": "Name",
    "chat.models.sortSizeAsc": "VRAM: small first",
    "chat.models.sortSizeDesc": "VRAM: large first",
    "chat.models.sortFavorite": "Favorites first",
    "chat.models.sortProvider": "Provider",
    "chat.models.sortRunning": "Running first",
  };
  return map[key] ?? key;
};

const defaultProps: React.ComponentProps<typeof ModelFilterPopover> = {
  currentFilterSortState: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
  modelFacets: { providers: [], labels: [] },
  isFilterActive: false,
  setRunningFilter: vi.fn(),
  setFilterSortState: vi.fn(),
  t,
};

const renderPopover = (overrides: Partial<typeof defaultProps> = {}) => {
  const props = { ...defaultProps, ...overrides };
  return {
    props,
    ...render(<ModelFilterPopover {...props} />),
  };
};

describe("ModelFilterPopover", () => {
  it("renders the filter trigger button", () => {
    renderPopover();
    expect(screen.getByRole("button", { name: "Filter options" })).toBeInTheDocument();
  });

  it("applies active style class when filter is active", () => {
    renderPopover({ isFilterActive: true });
    const btn = screen.getByRole("button", { name: "Filter options" });
    expect(btn).toHaveClass("bg-info");
  });

  it("does not apply active style when filter is inactive", () => {
    renderPopover({ isFilterActive: false });
    const btn = screen.getByRole("button", { name: "Filter options" });
    expect(btn).not.toHaveClass("bg-info");
  });

  it("opens popover on trigger button click", async () => {
    const user = userEvent.setup();
    renderPopover();
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    expect(screen.getByText("No active filters")).toBeInTheDocument();
    expect(screen.getByText("Provider")).toBeInTheDocument();
    expect(screen.getByText("Running state")).toBeInTheDocument();
    expect(screen.getByText("Capability")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Any capability" })).toHaveClass("text-foreground");
    expect(screen.getByText("ANY")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Reasoning enabled" })).toBeInTheDocument();
    expect(screen.getByText("Label")).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("does not render removed management, running-only, or sort controls", async () => {
    const user = userEvent.setup();
    renderPopover();
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    expect(screen.queryByText("Management")).not.toBeInTheDocument();
    expect(screen.queryByText("Running only")).not.toBeInTheDocument();
    expect(screen.queryByText("Sort")).not.toBeInTheDocument();
    expect(screen.queryByText("Family")).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("calls setFilterSortState when a provider chip changes", async () => {
    const user = userEvent.setup();
    const setFilterSortState = vi.fn();
    renderPopover({
      setFilterSortState,
      modelFacets: { providers: [{ value: trustedProviderId("openai"), label: "OpenAI" }], labels: [] },
    });
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    await user.click(screen.getByRole("radio", { name: "OpenAI" }));
    expect(setFilterSortState).toHaveBeenCalledWith({ providerId: trustedProviderId("openai") });
  });

  it("maps the any-provider choice back to a null provider filter", async () => {
    const user = userEvent.setup();
    const setFilterSortState = vi.fn();
    renderPopover({
      setFilterSortState,
      modelFacets: { providers: [{ value: trustedProviderId("openai"), label: "OpenAI" }], labels: [] },
      currentFilterSortState: { ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE, providerId: trustedProviderId("openai") },
    });
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    const anyProvider = screen.getByRole("radio", { name: "Any provider" });
    expect(anyProvider).not.toBeChecked();
    await user.click(anyProvider);
    expect(setFilterSortState).toHaveBeenCalledWith({ providerId: null });
  });

  it("keeps capability and labels as primary chip controls", async () => {
    const user = userEvent.setup();
    const setFilterSortState = vi.fn();
    renderPopover({
      setFilterSortState,
      modelFacets: {
        providers: [],
        labels: [{ value: "ml_fast01", label: "Fast", labelDefinition: fastLabelDefinition }],
      },
    });
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    await user.click(screen.getByRole("radio", { name: "Image Input" }));
    expect(screen.getByText("star")).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Fast" }));
    expect(setFilterSortState).toHaveBeenCalledWith({ capabilityFilter: "image_input" });
    expect(setFilterSortState).toHaveBeenCalledWith({
      labelFilterMode: "specific",
      labelId: fastLabelDefinition.label_id,
    });
  });

  it("selects and clears the reasoning enabled filter", async () => {
    const user = userEvent.setup();
    const setFilterSortState = vi.fn();
    const { rerender } = renderPopover({ setFilterSortState });
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    await user.click(screen.getByRole("radio", { name: "Reasoning enabled" }));
    expect(setFilterSortState).toHaveBeenCalledWith({ capabilityFilter: "reasoning_enabled" });

    rerender(
      <ModelFilterPopover
        {...defaultProps}
        setFilterSortState={setFilterSortState}
        currentFilterSortState={{ ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE, capabilityFilter: "reasoning_enabled" }}
        isFilterActive
      />,
    );
    expect(screen.getByRole("button", { name: "Reasoning enabled" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reasoning enabled" }));
    expect(setFilterSortState).toHaveBeenCalledWith({ capabilityFilter: "all" });
  });

  it("renders active chips and clears individual filters", async () => {
    const user = userEvent.setup();
    const setRunningFilter = vi.fn();
    renderPopover({
      currentFilterSortState: { ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE, runningFilter: "running" },
      isFilterActive: true,
      setRunningFilter,
    });
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    await user.click(screen.getByRole("button", { name: /Running/ }));
    expect(setRunningFilter).toHaveBeenCalledWith("all");
  });

  it("clears all active filters without changing sort", async () => {
    const user = userEvent.setup();
    const setFilterSortState = vi.fn();
    renderPopover({
      currentFilterSortState: {
        ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
        capabilityFilter: "image_input",
        sortMode: "favorite",
      },
      isFilterActive: true,
      setFilterSortState,
    });
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    await user.click(screen.getByRole("button", { name: "Clear all" }));
    expect(setFilterSortState).toHaveBeenCalledWith(
      expect.objectContaining({
        capabilityFilter: "all",
        runningFilter: "all",
        labelFilterMode: "all",
        labelId: null,
        providerId: null,
      }),
    );
    expect(setFilterSortState).not.toHaveBeenCalledWith(expect.objectContaining({ sortMode: "default" }));
  });

  it("adds a favorite filter chip and clears it", async () => {
    const user = userEvent.setup();
    const setFilterSortState = vi.fn();
    renderPopover({
      currentFilterSortState: { ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE, favoriteFilter: "favorite" },
      isFilterActive: true,
      setFilterSortState,
    });
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    expect(screen.getByRole("button", { name: /Favorites only/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Favorites only/ }));
    expect(setFilterSortState).toHaveBeenCalledWith({ favoriteFilter: "all" });
  });

  it("renders the active label chip with the label icon and name", async () => {
    const user = userEvent.setup();
    renderPopover({
      currentFilterSortState: {
        ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
        labelFilterMode: "specific",
        labelId: fastLabelDefinition.label_id,
      },
      isFilterActive: true,
      modelFacets: {
        providers: [],
        labels: [{ value: "ml_fast01", label: "Fast", labelDefinition: fastLabelDefinition }],
      },
    });
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    expect(screen.getByRole("button", { name: /Label: Fast/ })).toBeInTheDocument();
    expect(screen.getAllByText("star").length).toBeGreaterThan(0);
  });

  it("calls setFilterSortState when the favorite filter option changes", async () => {
    const user = userEvent.setup();
    const setFilterSortState = vi.fn();
    renderPopover({ setFilterSortState });
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    await user.click(screen.getByRole("radio", { name: "Favorites only" }));
    expect(setFilterSortState).toHaveBeenCalledWith({ favoriteFilter: "favorite" });
  });

  it("renders the size range as a slider instead of preset chips", async () => {
    const user = userEvent.setup();
    renderPopover();
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    expect(screen.getByRole("slider", { name: "Minimum VRAM size" })).toBeInTheDocument();
    expect(screen.getByRole("slider", { name: "Maximum VRAM size" })).toBeInTheDocument();
    expect(screen.getByRole("spinbutton", { name: "Minimum VRAM size" })).toHaveValue(0);
    expect(screen.getByRole("spinbutton", { name: "Maximum VRAM size" })).toHaveValue(64);
    expect(screen.getByText("GiB+")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Include models with unknown VRAM size" })).toBeChecked();
  });

  it("updates the size range from the inline number inputs", async () => {
    const user = userEvent.setup();
    const setFilterSortState = vi.fn();
    renderPopover({ setFilterSortState });
    await user.click(screen.getByRole("button", { name: "Filter options" }));

    const minInput = screen.getByRole("spinbutton", { name: "Minimum VRAM size" });
    await user.clear(minInput);
    await user.type(minInput, "4");
    await user.tab();
    expect(setFilterSortState).toHaveBeenCalledWith({
      sizeRange: { minBytes: gibToBytes(4), maxBytes: gibToBytes(64) },
    });

    const maxInput = screen.getByRole("spinbutton", { name: "Maximum VRAM size" });
    await user.clear(maxInput);
    await user.type(maxInput, "20");
    await user.tab();
    expect(setFilterSortState).toHaveBeenCalledWith({
      sizeRange: { minBytes: gibToBytes(4), maxBytes: gibToBytes(20) },
    });
  });

  it("adds a size range chip and an unknown-size chip, and clears them", async () => {
    const user = userEvent.setup();
    const setFilterSortState = vi.fn();
    renderPopover({
      currentFilterSortState: {
        ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
        sizeRange: { minBytes: gibToBytes(4), maxBytes: gibToBytes(20) },
        includeUnknownSize: false,
      },
      isFilterActive: true,
      setFilterSortState,
    });
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    expect(screen.getByRole("button", { name: /VRAM size: 4 GiB-20 GiB/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Excludes unknown VRAM size/ })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /VRAM size: 4 GiB-20 GiB/ }));
    expect(setFilterSortState).toHaveBeenCalledWith({ sizeRange: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.sizeRange });

    await user.click(screen.getByRole("button", { name: /Excludes unknown VRAM size/ }));
    expect(setFilterSortState).toHaveBeenCalledWith({ includeUnknownSize: true });
  });

  it("shows a size range chip with a + suffix when the upper bound is unbounded", async () => {
    const user = userEvent.setup();
    renderPopover({
      currentFilterSortState: {
        ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
        sizeRange: { minBytes: gibToBytes(10), maxBytes: gibToBytes(64) },
      },
      isFilterActive: true,
    });
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    expect(screen.getByRole("button", { name: /VRAM size: 10 GiB-64 GiB\+/ })).toBeInTheDocument();
  });

  it("unchecking include-unknown-size calls setFilterSortState", async () => {
    const user = userEvent.setup();
    const setFilterSortState = vi.fn();
    renderPopover({ setFilterSortState });
    await user.click(screen.getByRole("button", { name: "Filter options" }));
    await user.click(screen.getByRole("checkbox", { name: "Include models with unknown VRAM size" }));
    expect(setFilterSortState).toHaveBeenCalledWith({ includeUnknownSize: false });
  });

  it("renders sort in its own popover with all options visible at once", async () => {
    const user = userEvent.setup();
    const setFilterSortState = vi.fn();
    render(
      <ModelSortPopover
        currentFilterSortState={DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE}
        isSortActive={false}
        setFilterSortState={setFilterSortState}
        t={t}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Sort options" }));
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Name" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Favorites first" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Provider" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Running first" })).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Name" }));
    expect(setFilterSortState).toHaveBeenCalledWith({ sortMode: "name" });
  });

  it("selects an option from the full list without an expand step", async () => {
    const user = userEvent.setup();
    const setFilterSortState = vi.fn();
    render(
      <ModelSortPopover
        currentFilterSortState={DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE}
        isSortActive={false}
        setFilterSortState={setFilterSortState}
        t={t}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Sort options" }));
    expect(screen.queryByRole("button", { name: /more sort options/i })).not.toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Provider" }));
    expect(setFilterSortState).toHaveBeenCalledWith({ sortMode: "provider" });
  });
});
