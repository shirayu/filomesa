import { useCallback, useState } from "react";
import { inferTextAttachmentSyntax, type TextAttachmentSyntax } from "@/features/chat/attachments/textAttachmentSyntax";
import type { SaveResult, TextAttachmentEditRejectionReason } from "@/features/chat/attachments/textFileIngestion";
import type { TextAttachmentPreviewItem } from "./textAttachmentPreviewItem";

export interface RequestCloseResult {
  needsConfirmation: boolean;
}

export interface UseTextAttachmentEditorStateReturn {
  draftText: string;
  draftFilename: string;
  syntax: TextAttachmentSyntax;
  errorReason: TextAttachmentEditRejectionReason | null;
  isExpanded: boolean;
  isDirty: boolean;
  setDraftText: (value: string) => void;
  setDraftFilename: (value: string) => void;
  setSyntax: (value: TextAttachmentSyntax) => void;
  setIsExpanded: (value: boolean) => void;
  /** Dirty => caller must confirm before actually closing; not dirty => safe to close immediately. */
  requestClose: () => RequestCloseResult;
  /** Discards the draft back to the item's last-saved values (used after a confirmed discard). */
  resetDraft: () => void;
  save: () => SaveResult;
}

/**
 * Owns the text attachment editor's draft state (text/filename/syntax/error/
 * expanded) and the pure state transitions around it: dirty computation,
 * close-intent confirmation, and save. Deliberately has no knowledge of
 * JSX, Sheet/Dialog/Radix, or external-action blocking (that is the caller's
 * job) so
 * this hook stays testable as plain state logic.
 *
 * `item` is expected to be stable for the lifetime of a single editor session.
 */
export function useTextAttachmentEditorState(
  item: TextAttachmentPreviewItem,
  onSave: (newText: string, newFilename: string) => SaveResult,
): UseTextAttachmentEditorStateReturn {
  const [draftText, setDraftText] = useState(item.text);
  const [draftFilename, setDraftFilename] = useState(item.filename);
  const [syntax, setSyntax] = useState<TextAttachmentSyntax>(() => inferTextAttachmentSyntax(item.filename));
  const [errorReason, setErrorReason] = useState<TextAttachmentEditRejectionReason | null>(null);
  const [isExpanded, setIsExpanded] = useState(false);

  const isDirty = draftText !== item.text || draftFilename !== item.filename;

  const setDraftTextAndClearError = useCallback((value: string) => {
    setDraftText(value);
    setErrorReason(null);
  }, []);

  const setDraftFilenameAndClearError = useCallback((value: string) => {
    setDraftFilename(value);
    setErrorReason(null);
  }, []);

  const requestClose = useCallback((): RequestCloseResult => {
    return { needsConfirmation: isDirty };
  }, [isDirty]);

  const resetDraft = useCallback(() => {
    setDraftText(item.text);
    setDraftFilename(item.filename);
    setErrorReason(null);
  }, [item.text, item.filename]);

  const save = useCallback((): SaveResult => {
    const result = onSave(draftText, draftFilename);
    if (!result.ok) {
      setErrorReason(result.reason);
    } else {
      setErrorReason(null);
    }
    return result;
  }, [draftText, draftFilename, onSave]);

  return {
    draftText,
    draftFilename,
    syntax,
    errorReason,
    isExpanded,
    isDirty,
    setDraftText: setDraftTextAndClearError,
    setDraftFilename: setDraftFilenameAndClearError,
    setSyntax,
    setIsExpanded,
    requestClose,
    resetDraft,
    save,
  };
}
