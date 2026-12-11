import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";

/** Local stream part IDs and canonical persistence part IDs have different owners. */
export const preservesRetainedPartialContent = (
  retainedParts: Message["parts"],
  canonicalParts: ChatMessageResponse["parts"],
): boolean =>
  retainedParts.length > 0 &&
  retainedParts.every((part, index) => {
    const canonical = canonicalParts[index];
    if (part.type === "text" && "text" in part && typeof part.text === "string") {
      return (
        canonical?.type === "text" &&
        "text" in canonical &&
        typeof canonical.text === "string" &&
        canonical.text.startsWith(part.text)
      );
    }
    if (part.type === "reasoning" && "thinking" in part && typeof part.thinking === "string") {
      return (
        canonical?.type === "reasoning" &&
        "thinking" in canonical &&
        typeof canonical.thinking === "string" &&
        canonical.thinking.startsWith(part.thinking)
      );
    }
    return false;
  });
