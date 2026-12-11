import type { ReactNode } from "react";
import { ModelCapabilityDisplay, ModelReasoningDisplay } from "@/components/ModelCapabilityDisplay";
import type { ByteSize } from "@/types/semantic-types.gen";
import { formatBytes } from "@/utils/formatBytes";
import { getModelCapabilityFilterLabel } from "@/utils/modelCapabilityPresentation";
import { MODEL_SIZE_RANGE_MAX_BYTES, noProviderId } from "@/utils/modelSelectorStorage";
import type { ModelSelectorFacetOption, ModelSelectorFilterSortState } from "@/utils/modelSelectorView";
import { DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE, type ModelRunningFilter } from "@/utils/modelSelectorView";

function formatSizeRangeBound(sizeBytes: ByteSize): string {
  return sizeBytes >= MODEL_SIZE_RANGE_MAX_BYTES ? `${formatBytes(sizeBytes)}+` : formatBytes(sizeBytes);
}

export interface ModelSelectorFacetsForChips {
  providers: ModelSelectorFacetOption[];
  labels: ModelSelectorFacetOption[];
}

export interface ActiveFilterChip {
  key: string;
  label: string;
  content?: ReactNode;
  clear: () => void;
}

type SetFilterSortState = (patch: Partial<Omit<ModelSelectorFilterSortState, "version">>) => void;

function optionLabel(options: ModelSelectorFacetOption[], value: string | null): string | null {
  if (value === null) return null;
  return options.find((option) => option.value === value)?.label ?? value;
}

function buildSizeFilterChips(
  state: ModelSelectorFilterSortState,
  setFilterSortState: SetFilterSortState,
  t: (key: string) => string,
): ActiveFilterChip[] {
  const chips: ActiveFilterChip[] = [];
  const isSizeRangeActive =
    state.sizeRange.minBytes !== DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.sizeRange.minBytes ||
    state.sizeRange.maxBytes !== DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.sizeRange.maxBytes;
  if (isSizeRangeActive) {
    chips.push({
      key: "size",
      label: `${t("chat.models.sizeFilter")}: ${formatBytes(state.sizeRange.minBytes)}-${formatSizeRangeBound(state.sizeRange.maxBytes)}`,
      clear: () => setFilterSortState({ sizeRange: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.sizeRange }),
    });
  }
  if (!state.includeUnknownSize) {
    chips.push({
      key: "size-unknown",
      label: t("chat.models.sizeExcludeUnknownActive"),
      clear: () => setFilterSortState({ includeUnknownSize: true }),
    });
  }
  return chips;
}

function buildLabelFilterChip(
  state: ModelSelectorFilterSortState,
  facets: ModelSelectorFacetsForChips,
  setFilterSortState: SetFilterSortState,
  t: (key: string) => string,
): ActiveFilterChip | null {
  if (state.labelFilterMode === "any" || state.labelFilterMode === "none") {
    return {
      key: "label",
      label: state.labelFilterMode === "any" ? t("chat.models.labelAny") : t("chat.models.labelNone"),
      clear: () => setFilterSortState({ labelFilterMode: "all", labelId: null }),
    };
  }
  if (state.labelFilterMode === "specific" && state.labelId !== null) {
    return {
      key: "label",
      label: `${t("chat.models.labelFilter")}: ${optionLabel(facets.labels, state.labelId)}`,
      clear: () => setFilterSortState({ labelFilterMode: "all", labelId: null }),
    };
  }
  return null;
}

export function buildActiveFilterChips({
  state,
  facets,
  setRunningFilter,
  setFilterSortState,
  t,
}: {
  state: ModelSelectorFilterSortState;
  facets: ModelSelectorFacetsForChips;
  setRunningFilter: (value: ModelRunningFilter) => void;
  setFilterSortState: SetFilterSortState;
  t: (key: string) => string;
}): ActiveFilterChip[] {
  const chips: ActiveFilterChip[] = [];
  if (state.capabilityFilter !== "all") {
    chips.push({
      key: "capability",
      label: getModelCapabilityFilterLabel(state.capabilityFilter, t),
      content:
        state.capabilityFilter === "reasoning_enabled" ? (
          <ModelReasoningDisplay
            support="supported"
            t={t}
            display={{ label: t("chat.models.reasoningEnabled"), variant: "option", active: true }}
          />
        ) : (
          <ModelCapabilityDisplay capability={state.capabilityFilter} variant="option" t={t} active />
        ),
      clear: () => setFilterSortState({ capabilityFilter: "all" }),
    });
  }
  if (state.runningFilter !== "all") {
    chips.push({
      key: "running",
      label: state.runningFilter === "running" ? t("chat.models.runningRunning") : t("chat.models.runningStopped"),
      clear: () => setRunningFilter("all"),
    });
  }
  chips.push(...buildSizeFilterChips(state, setFilterSortState, t));
  if (state.favoriteFilter === "favorite") {
    chips.push({
      key: "favorite",
      label: t("chat.models.favoriteFilterActive"),
      clear: () => setFilterSortState({ favoriteFilter: "all" }),
    });
  }
  if (state.providerId !== null) {
    chips.push({
      key: "provider",
      label: `${t("chat.models.providerFilter")}: ${optionLabel(facets.providers, state.providerId)}`,
      clear: () => setFilterSortState({ providerId: noProviderId() }),
    });
  }
  const labelChip = buildLabelFilterChip(state, facets, setFilterSortState, t);
  if (labelChip) chips.push(labelChip);
  return chips;
}
