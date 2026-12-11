export const CONTRACT_DEFAULT_TARGETS: ReadonlyMap<string, string> = new Map([
  ["client_image_resize_effective", "USER_SETTING_DEFAULTS.client_image_resize_effective"],
  ["long_text_paste_auto_attach_threshold_bytes", "USER_SETTING_DEFAULTS.long_text_paste_auto_attach_threshold_bytes"],
  ["message_text_max_bytes", "USER_SETTING_DEFAULTS.message_text_max_bytes"],
  ["execution_priority", "WORKFLOW_DEFAULTS.EXECUTION_PRIORITY"],
  ["enabled", "WORKFLOW_DEFAULTS.EVENT_ENABLED"],
  ["when", "WORKFLOW_DEFAULTS.WHEN"],
  ["timeout", "PROVIDER_DEFAULTS.timeout"],
  ["is_active", "PROVIDER_DEFAULTS.is_active"],
  ["pin_favorite_models_first", "USER_SETTING_DEFAULTS.chat_model_view.pin_favorite_models_first"],
  ["grouping_mode", "USER_SETTING_DEFAULTS.chat_model_view.grouping_mode"],
  ["version", "USER_SETTING_DEFAULTS.chat_model_view.filter_sort_state.version"],
  ["capability_filter", "USER_SETTING_DEFAULTS.chat_model_view.filter_sort_state.capability_filter"],
  ["running_filter", "USER_SETTING_DEFAULTS.chat_model_view.filter_sort_state.running_filter"],
  ["min_bytes", "USER_SETTING_DEFAULTS.chat_model_view.filter_sort_state.min_bytes"],
  ["max_bytes", "USER_SETTING_DEFAULTS.chat_model_view.filter_sort_state.max_bytes"],
  ["include_unknown_size", "USER_SETTING_DEFAULTS.chat_model_view.filter_sort_state.include_unknown_size"],
  ["favorite_filter", "USER_SETTING_DEFAULTS.chat_model_view.filter_sort_state.favorite_filter"],
  ["provider_id", "USER_SETTING_DEFAULTS.chat_model_view.filter_sort_state.provider_id"],
  ["label_filter_mode", "USER_SETTING_DEFAULTS.chat_model_view.filter_sort_state.label_filter_mode"],
  ["label_id", "USER_SETTING_DEFAULTS.chat_model_view.filter_sort_state.label_id"],
  ["sort_mode", "USER_SETTING_DEFAULTS.chat_model_view.filter_sort_state.sort_mode"],
]);

export const GENERIC_PROVIDER_DEFAULT_FIELDS = new Set(["timeout", "is_active"]);
export const PROVIDER_CONTEXT_FIELD_NAMES = new Set(["provider_type", "base_url", "api_key", "model_management_url"]);
export const GENERIC_WORKFLOW_EVENT_DEFAULT_FIELDS = new Set(["enabled", "when"]);
export const WORKFLOW_EVENT_RECEIVER_NAMES = new Set(["event", "workflowEvent"]);
export const WORKFLOW_EVENT_CONTEXT_FIELD_NAMES = new Set(["trigger", "steps"]);
export const MODEL_SELECTOR_DEFAULT_FIELDS = new Set([
  "pin_favorite_models_first",
  "grouping_mode",
  "version",
  "capability_filter",
  "running_filter",
  "min_bytes",
  "max_bytes",
  "include_unknown_size",
  "favorite_filter",
  "provider_id",
  "label_filter_mode",
  "label_id",
  "sort_mode",
]);

// regex: justified - parses repository source for repository analysis or contract tooling
export const API_ROUTE_LITERAL_PATTERN = /^\/(?:api|auth)\/[^\s]*$/;
export const GENERATED_STRING_CONSTANT_TARGETS: ReadonlyMap<string, string> = new Map([
  ["/api/media/pending/deletions", "MEDIA_PENDING_DELETE_ENDPOINT"],
  ["/api/media/assets/{media_asset_id}/content", "MEDIA_CONTENT_ENDPOINT_TEMPLATE"],
]);
export const GENERATED_NUMERIC_CONSTANT_TARGETS: ReadonlyMap<number, string> = new Map([
  [100, "MAX_PENDING_DELETE_KEYS"],
]);
