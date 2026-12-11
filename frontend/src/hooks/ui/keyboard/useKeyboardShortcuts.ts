import { useEffect } from "react";
import type { KeyboardShortcutHookOptions } from "@/types/keyboard";

const isElementEditable = (element: Element): boolean => {
  const tagName = element.tagName;
  if (tagName === "INPUT" || tagName === "TEXTAREA") {
    return true;
  }
  if (element instanceof HTMLElement && element.contentEditable === "true") {
    return true;
  }
  return false;
};

const matchesKeyboardEvent = (
  event: KeyboardEvent,
  key: string,
  ctrlKey = false,
  altKey = false,
  shiftKey = false,
  metaKey = false,
): boolean => {
  return (
    event.key === key &&
    event.ctrlKey === ctrlKey &&
    event.altKey === altKey &&
    event.shiftKey === shiftKey &&
    event.metaKey === metaKey
  );
};

export const useKeyboardShortcuts = ({ shortcuts, enabled = true }: KeyboardShortcutHookOptions) => {
  useEffect(() => {
    if (!enabled || shortcuts.length === 0) {
      return;
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.isComposing) {
        return;
      }

      const activeElement = document.activeElement;
      const isInEditableElement = Boolean(activeElement && isElementEditable(activeElement));

      // Find matching shortcut
      const matchingShortcut = shortcuts.find(
        (shortcut) =>
          (!isInEditableElement || shortcut.allowInEditable === true) &&
          matchesKeyboardEvent(
            event,
            shortcut.key,
            shortcut.ctrlKey,
            shortcut.altKey,
            shortcut.shiftKey,
            shortcut.metaKey,
          ),
      );

      if (!matchingShortcut) {
        return;
      }

      // Check condition if provided
      if (matchingShortcut.condition && !matchingShortcut.condition()) {
        return;
      }

      // Prevent default behavior if requested
      if (matchingShortcut.preventDefault !== false) {
        event.preventDefault();
      }

      // Execute action
      matchingShortcut.action();
    };

    document.addEventListener("keydown", handleKeyDown, { capture: true });
    return () => document.removeEventListener("keydown", handleKeyDown, { capture: true });
  }, [shortcuts, enabled]);
};
