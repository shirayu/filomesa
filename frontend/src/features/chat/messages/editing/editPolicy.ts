import { MESSAGE_ROLE, MESSAGE_ROLE_VALUES, type MessageRole } from "@/types/api/contracts.gen";

export const isPersistedMessageRole = (value: unknown): value is MessageRole =>
  typeof value === "string" && MESSAGE_ROLE_VALUES.some((candidate) => candidate === value);

export const getEditSubmitPolicy = (
  role: MessageRole,
  hasAttachmentChanges: boolean,
): { allowed: boolean; behavior: "generate" | "continue" | "none" } => {
  if (role === MESSAGE_ROLE.USER) return { allowed: true, behavior: "generate" };
  if (role === MESSAGE_ROLE.ASSISTANT) {
    return { allowed: !hasAttachmentChanges, behavior: hasAttachmentChanges ? "none" : "continue" };
  }
  return { allowed: false, behavior: "none" };
};
