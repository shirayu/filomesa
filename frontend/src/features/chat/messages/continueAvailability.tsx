import { createContext, type ReactNode, useContext } from "react";
import { useTranslation } from "react-i18next";
import { isStructuredResponseFormat } from "@/features/chat/parameters/structuredOutput/structuredOutput";
import type { Message } from "@/types/chat";

export type ContinueUnavailableKind = "composer" | "message";

/**
 * Continue cannot resume a grammar-constrained generation. Decided from the composer's structured
 * output selection or from the target message's generation record only; the backend remains the
 * authority and rejects the same cases.
 */
export const getContinueUnavailableKind = (
  message: Message,
  composerStructuredOutputActive: boolean,
): ContinueUnavailableKind | null => {
  if (composerStructuredOutputActive) return "composer";
  if (isStructuredResponseFormat(message.generation_request?.chat_params?.response_format)) return "message";
  return null;
};

const ComposerStructuredOutputContext = createContext(false);

export const ComposerStructuredOutputProvider = ({ active, children }: { active: boolean; children: ReactNode }) => (
  <ComposerStructuredOutputContext.Provider value={active}>{children}</ComposerStructuredOutputContext.Provider>
);

/** Reason text when continue is unavailable for structured output, otherwise undefined. */
export const useContinueUnavailableReason = (message: Message): string | undefined => {
  const { t } = useTranslation();
  const composerActive = useContext(ComposerStructuredOutputContext);
  const kind = getContinueUnavailableKind(message, composerActive);
  return kind === null ? undefined : t(`chat.parameters.generation.structuredOutput.continueUnavailable.${kind}`);
};
