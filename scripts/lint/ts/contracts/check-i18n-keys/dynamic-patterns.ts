/**
 * Canonical list of i18n key prefixes built from a runtime value (e.g. t(`foo.${level}`)) that
 * the static checker cannot resolve on its own. Single source of truth consumed by both the CLI
 * entry point (scripts/lint/ts/contracts/check-i18n-keys.ts) and the in-process runner (scripts/lint/ts/repo/run-ts-lints.ts) so
 * the two invocation paths cannot drift out of sync.
 */
export const DYNAMIC_I18N_PATTERNS: readonly string[] = [
  "chat.parameters.prompt.templateFields.",
  "chat.shortcuts.",
  "media.variantKind.",
  "chat.attachment.editor.syntax.",
  "chat.attachment.editor.editRejection.",
  "notifications.center.levels.",
  "notifications.center.sources.",
  "admin.media.assets.cleanupStatusOptions.",
];
