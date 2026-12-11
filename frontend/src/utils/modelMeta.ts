import { MODEL_SELECTOR_SETTINGS_DEFAULTS, USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type {
  ChatModelViewSettings as ApiChatModelViewSettings,
  ModelSelectorSettings as ApiModelSelectorSettings,
  ChatModelGroupingMode,
  ContextWindowOverride,
} from "@/types/api/types.gen";
import type { ModelSelectorFilterSortState } from "./modelSelectorStorage";
import { fromApiFilterSortState, toApiFilterSortState } from "./modelSelectorStorage";

const GENERATED_CHAT_MODEL_VIEW_DEFAULTS = USER_SETTING_DEFAULTS.settings.chat.chat_model_view;

export interface ModelSelectorSettings {
  contextWindowOverrides: ContextWindowOverride[];
}

export interface ChatModelViewSettings {
  pinFavoriteModelsFirst: boolean;
  groupingMode: ChatModelGroupingMode;
  filterSortState: ModelSelectorFilterSortState;
}

export type ChatModelViewPatch = {
  pinFavoriteModelsFirst?: boolean;
  groupingMode?: ChatModelGroupingMode;
  filterSortState?: Partial<Omit<ModelSelectorFilterSortState, "version">>;
};

export function applyChatModelViewPatch(
  settings: ChatModelViewSettings,
  patch: ChatModelViewPatch,
): ChatModelViewSettings {
  return {
    ...settings,
    ...(patch.pinFavoriteModelsFirst === undefined ? {} : { pinFavoriteModelsFirst: patch.pinFavoriteModelsFirst }),
    ...(patch.groupingMode === undefined ? {} : { groupingMode: patch.groupingMode }),
    filterSortState:
      patch.filterSortState === undefined
        ? settings.filterSortState
        : { ...settings.filterSortState, ...patch.filterSortState },
  };
}

export function toApiSettings(s: ModelSelectorSettings): ApiModelSelectorSettings {
  return {
    context_window_overrides: s.contextWindowOverrides,
  };
}

export function fromApiSettings(api: ApiModelSelectorSettings | null | undefined): ModelSelectorSettings {
  return {
    contextWindowOverrides:
      api?.context_window_overrides ?? MODEL_SELECTOR_SETTINGS_DEFAULTS.context_window_overrides ?? [],
  };
}

export const DEFAULT_MODEL_SELECTOR_SETTINGS: ModelSelectorSettings = fromApiSettings(undefined);

export function fromApiChatModelView(api: ApiChatModelViewSettings | null | undefined): ChatModelViewSettings {
  return {
    pinFavoriteModelsFirst:
      api?.pin_favorite_models_first ?? GENERATED_CHAT_MODEL_VIEW_DEFAULTS.pin_favorite_models_first,
    groupingMode: api?.grouping_mode ?? GENERATED_CHAT_MODEL_VIEW_DEFAULTS.grouping_mode,
    filterSortState: fromApiFilterSortState(
      api?.filter_sort_state ?? GENERATED_CHAT_MODEL_VIEW_DEFAULTS.filter_sort_state,
    ),
  };
}

export const DEFAULT_CHAT_MODEL_VIEW_SETTINGS: ChatModelViewSettings = fromApiChatModelView(
  USER_SETTING_DEFAULTS.settings.chat.chat_model_view,
);

export function toApiChatModelView(settings: ChatModelViewSettings): ApiChatModelViewSettings {
  return {
    pin_favorite_models_first: settings.pinFavoriteModelsFirst,
    grouping_mode: settings.groupingMode,
    filter_sort_state: toApiFilterSortState(settings.filterSortState),
  };
}
