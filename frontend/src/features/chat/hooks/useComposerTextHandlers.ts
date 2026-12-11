import { useCallback } from "react";
import type { ClientAttachmentId } from "@/types/local-ids";
import type { ByteSize } from "@/types/semantic-types.gen";

export interface UseComposerTextHandlersOptions {
  attachDisabled: boolean;
  longTextPasteAutoAttachThresholdBytes: ByteSize | null;
  attachPastedText: (text: string) => void;
  restoreTextFile: (clientId: ClientAttachmentId) => { text: string } | null;
  setInputValue: (update: (current: string) => string) => void;
}

/**
 * Derived paste/restore callbacks for the composer's text input, split out
 * of ChatComposer to keep that component focused on layout and wiring.
 */
export function useComposerTextHandlers({
  attachDisabled,
  longTextPasteAutoAttachThresholdBytes,
  attachPastedText,
  restoreTextFile,
  setInputValue,
}: UseComposerTextHandlersOptions) {
  const handlePasteText = useCallback(
    (text: string): boolean => {
      const threshold = longTextPasteAutoAttachThresholdBytes;
      if (attachDisabled || threshold === null || text === "") return false;
      if (new Blob([text]).size < threshold) return false;
      attachPastedText(text);
      return true;
    },
    [attachDisabled, attachPastedText, longTextPasteAutoAttachThresholdBytes],
  );

  const handleRestoreTextFile = useCallback(
    (clientId: ClientAttachmentId) => {
      const file = restoreTextFile(clientId);
      if (!file) return;
      setInputValue((current) => (current === "" ? file.text : `${current}\n${file.text}`));
    },
    [restoreTextFile, setInputValue],
  );

  return { handlePasteText, handleRestoreTextFile };
}
