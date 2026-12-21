import { useCallback, useMemo, useState } from "react";
import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import {
  INITIAL_STRUCTURED_OUTPUT_DRAFT,
  resolveStructuredOutput,
  type StructuredOutputDraft,
  type StructuredOutputMode,
  type StructuredOutputResolution,
} from "./structuredOutput";

export type StructuredOutputSelection = {
  draft: StructuredOutputDraft;
  resolution: StructuredOutputResolution;
  /** True when the composer asks for JSON output (valid or not); continue must be unavailable. */
  isActive: boolean;
  setMode: (mode: StructuredOutputMode) => void;
  setSchemaText: (schemaText: string) => void;
};

/**
 * Session-scoped structured output override. Kept through initial chat save promotion and model
 * switches, cleared when the chat composer scope changes; never persisted.
 */
export const useStructuredOutputSelection = (sessionScopeKey: ChatBoundaryKey): StructuredOutputSelection => {
  const [draft, setDraft] = useState<StructuredOutputDraft>(INITIAL_STRUCTURED_OUTPUT_DRAFT);
  const [scopeKey, setScopeKey] = useState(sessionScopeKey);

  if (scopeKey !== sessionScopeKey) {
    setScopeKey(sessionScopeKey);
    setDraft(INITIAL_STRUCTURED_OUTPUT_DRAFT);
  }

  const resolution = useMemo(() => resolveStructuredOutput(draft), [draft]);
  const setMode = useCallback((mode: StructuredOutputMode) => setDraft((prev) => ({ ...prev, mode })), []);
  const setSchemaText = useCallback((schemaText: string) => setDraft((prev) => ({ ...prev, schemaText })), []);

  return {
    draft,
    resolution,
    isActive: draft.mode !== INITIAL_STRUCTURED_OUTPUT_DRAFT.mode,
    setMode,
    setSchemaText,
  };
};
