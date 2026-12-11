import type { ChatTree } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { getSiblingNodes } from "./navigation";
import { resolveActiveBranchNodes } from "./traversal";

/**
 * One row of the active-branch outline: the message id at this position plus the
 * branch-point marker describing the sibling count at the point where this message
 * was chosen among alternatives. `siblingCount` is 1 (no marker) when the message has
 * no siblings.
 */
export interface OutlineEntry {
  messageId: MessageId;
  siblingCount: number;
}

/**
 * Builds one outline row per message on the active branch (root to leafId), in order.
 * `siblingCount` for each row is the number of sibling nodes sharing that message's
 * parent, so a value greater than 1 marks a branch point on the active path.
 * Delegates root-to-leaf resolution to `resolveActiveBranchNodes`, the same traversal that
 * produces the `messages` array shown by `MessageList`, so a null or unresolved
 * `leafId` falls back to the latest leaf identically to that path.
 */
export const getOutlineEntries = (tree: ChatTree, leafId: MessageId | null): OutlineEntry[] => {
  const nodes = resolveActiveBranchNodes(tree, leafId);

  const entries: OutlineEntry[] = [];
  for (const node of nodes) {
    const messageId = node.message.id;
    if (!messageId) continue;
    const siblingCount = getSiblingNodes(tree, messageId).length;
    entries.push({ messageId, siblingCount });
  }

  return entries;
};
