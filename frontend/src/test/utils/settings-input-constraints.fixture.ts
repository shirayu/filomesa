import { adminSettingsInputConstraintFixtures } from "./settings-input-constraints.admin.fixture";
import { userSettingsInputConstraintFixtures } from "./settings-input-constraints.user.fixture";

export type { SettingsInputConstraintFixture } from "./settings-input-constraints.types";

export const settingsInputConstraintFixtures = [
  ...adminSettingsInputConstraintFixtures,
  ...userSettingsInputConstraintFixtures,
] as const;

export const settingsInputConstraintExcludedFields = [
  "admin-llm-catalog.ttl_seconds",
  "admin-model-selector.context_window_overrides",
  "user-media.temporary_attachment_retention_hours",
] as const;
