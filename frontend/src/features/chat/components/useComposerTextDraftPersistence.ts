import { useCallback, useEffect, useRef, useState } from "react";
import type { ChatComposerProps } from "./ChatComposer.types";
import { clearComposerTextDraft, readComposerTextDraft, writeComposerTextDraft } from "./composerTextDraftStorage";

const isHardReload = (): boolean =>
  typeof performance !== "undefined" &&
  performance.getEntriesByType("navigation").some((entry) => "type" in entry && entry.type === "reload");

const restoreComposerTextDraft = ({
  userId,
  chatBoundaryKey,
  inputValueRef,
  setInputValue,
}: {
  userId: NonNullable<ChatComposerProps["identity"]["userId"]>;
  chatBoundaryKey: ChatComposerProps["identity"]["chatBoundaryKey"];
  inputValueRef: { current: string };
  setInputValue: (value: string) => void;
}): void => {
  if (!isHardReload()) return;

  const storedDraft = readComposerTextDraft();
  const matchesIdentity = storedDraft?.userId === userId && storedDraft?.chatBoundaryKey === chatBoundaryKey;
  if (storedDraft && matchesIdentity && inputValueRef.current === "") {
    inputValueRef.current = storedDraft.text;
    setInputValue(storedDraft.text);
  } else if (storedDraft && !matchesIdentity) {
    clearComposerTextDraft();
  }
};

export const useComposerTextDraftPersistence = ({
  identity,
  isTempMode,
  isSettingLoading,
  enabled,
}: {
  identity: ChatComposerProps["identity"];
  isTempMode?: boolean;
  isSettingLoading: boolean;
  enabled: boolean;
}) => {
  const [inputValue, setInputValue] = useState("");
  const inputValueRef = useRef("");
  const hydrationCompleteRef = useRef(false);

  const updateComposerText = useCallback(
    (value: string) => {
      inputValueRef.current = value;
      setInputValue(value);
      if (!enabled || isTempMode || identity.userId === null) return;
      if (value === "") {
        clearComposerTextDraft();
        return;
      }
      writeComposerTextDraft({ userId: identity.userId, chatBoundaryKey: identity.chatBoundaryKey, text: value });
    },
    [enabled, identity.chatBoundaryKey, identity.userId, isTempMode],
  );

  const updateComposerTextFromCurrent = useCallback(
    (update: (current: string) => string) => updateComposerText(update(inputValueRef.current)),
    [updateComposerText],
  );

  useEffect(() => {
    if (isSettingLoading || hydrationCompleteRef.current) return;
    if (!enabled) {
      clearComposerTextDraft();
      hydrationCompleteRef.current = true;
      return;
    }
    if (isTempMode || identity.userId === null) {
      hydrationCompleteRef.current = true;
      return;
    }
    restoreComposerTextDraft({
      userId: identity.userId,
      chatBoundaryKey: identity.chatBoundaryKey,
      inputValueRef,
      setInputValue,
    });
    hydrationCompleteRef.current = true;
  }, [enabled, identity.chatBoundaryKey, identity.userId, isSettingLoading, isTempMode]);

  return { inputValue, updateComposerText, updateComposerTextFromCurrent };
};
