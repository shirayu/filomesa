import { type Dispatch, type RefObject, type SetStateAction, useCallback, useRef } from "react";
import { CHAT_ROLE_ORDER, type ChatAuthoringMode } from "@/features/chat/shared/roles";

export interface SessionControls {
  focusTextarea: () => void;
  toggleModelSelect: () => void;
  registerModelSelectToggle: (toggle: () => void) => void;
  toggleSendRole: () => void;
}

/** Owns the composer focus/model-select-toggle/role-cycling controls surfaced to the page. */
export const useSessionControls = (
  textareaRef: RefObject<HTMLTextAreaElement | null>,
  setSelectedRole: Dispatch<SetStateAction<ChatAuthoringMode>>,
): SessionControls => {
  const modelSelectToggleRef = useRef<(() => void) | null>(null);

  const focusTextarea = useCallback(() => {
    const element = textareaRef.current;
    if (element) {
      element.focus();
    }
  }, [textareaRef]);

  const toggleModelSelect = useCallback(() => {
    modelSelectToggleRef.current?.();
  }, []);

  const registerModelSelectToggle = useCallback((toggle: () => void) => {
    modelSelectToggleRef.current = toggle;
  }, []);

  const toggleSendRole = useCallback(() => {
    setSelectedRole((currentRole) => {
      const currentIndex = CHAT_ROLE_ORDER.indexOf(currentRole);
      const nextIndex = (currentIndex + 1) % CHAT_ROLE_ORDER.length;
      return CHAT_ROLE_ORDER[nextIndex];
    });
  }, [setSelectedRole]);

  return { focusTextarea, toggleModelSelect, registerModelSelectToggle, toggleSendRole };
};
