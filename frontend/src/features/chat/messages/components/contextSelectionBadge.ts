import type { ChatPromptConfig, GenerationContextSelection } from "@/types/api/types.gen";

export type ContextSelectionBadge = { mode: "current_only" } | { mode: "history"; count: number } | null;

const isValidCount = (count: unknown): count is number =>
  typeof count === "number" && Number.isSafeInteger(count) && count >= 0;

export const resolveContextSelectionBadge = (
  selection: GenerationContextSelection | null | undefined,
  config: ChatPromptConfig | null | undefined,
): ContextSelectionBadge => {
  if (!selection || !Array.isArray(selection.message_ids)) return null;
  const limit = config?.history_message_count;
  if (limit === 0) return selection.message_ids.length === 0 ? { mode: "current_only" } : null;
  if (limit === undefined || limit === null || !isValidCount(limit) || limit <= 0) return null;

  const count = selection.selected_message_count;
  if (!isValidCount(count) || count === 0 || count > limit) return null;
  return { mode: "history", count };
};
