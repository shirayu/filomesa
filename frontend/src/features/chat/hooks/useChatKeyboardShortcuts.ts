import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import {
  CHAT_SHORTCUT_DEFINITIONS,
  type ChatShortcutAction,
  type ChatShortcutVariant,
} from "@/constants/chatShortcuts";
import { useKeyboardShortcuts } from "@/hooks/ui/keyboard/useKeyboardShortcuts";
import type { ChatKeyboardShortcuts, KeyboardShortcutConfig } from "@/types/keyboard";

interface UseChatKeyboardShortcutsOptions {
  isLoading: boolean;
  focusInput: () => void;
  stopMessage: () => void;
  toggleSendRole: () => void;
  scrollToLatest: () => void;
  toggleModelSelect: () => void;
  jumpToPreviousMessage: () => void;
  jumpToNextMessage: () => void;
  openMessageNavigation: () => void;
  openMessageSearch?: () => void;
  enabled?: boolean;
}

export const useChatKeyboardShortcuts = ({
  isLoading,
  focusInput,
  stopMessage,
  toggleSendRole,
  scrollToLatest,
  toggleModelSelect,
  jumpToPreviousMessage,
  jumpToNextMessage,
  openMessageNavigation,
  openMessageSearch = () => undefined,
  enabled = true,
}: UseChatKeyboardShortcutsOptions): ChatKeyboardShortcuts => {
  const { t } = useTranslation();
  const shortcuts: KeyboardShortcutConfig[] = useMemo(() => {
    const actionMap: Record<ChatShortcutAction, () => void> = {
      focusInput,
      stopMessage,
      toggleSendRole,
      scrollToLatest,
      toggleModelSelect,
      jumpToPreviousMessage,
      jumpToNextMessage,
      openMessageNavigation,
      openMessageSearch,
    };
    const labels: Record<ChatShortcutAction, string> = {
      focusInput: t("chat.shortcuts.focusInput"),
      stopMessage: t("chat.shortcuts.stopStreaming"),
      toggleSendRole: t("chat.shortcuts.toggleSendRole"),
      scrollToLatest: t("chat.shortcuts.scrollToLatest"),
      toggleModelSelect: t("chat.shortcuts.toggleModelSelect"),
      jumpToPreviousMessage: t("chat.shortcuts.jumpToPreviousMessage"),
      jumpToNextMessage: t("chat.shortcuts.jumpToNextMessage"),
      openMessageNavigation: t("chat.shortcuts.openMessageNavigation"),
      openMessageSearch: t("chat.shortcuts.openMessageSearch"),
    };

    const conditionMap: Record<string, (() => boolean) | undefined> = {
      idle: () => !isLoading,
      loading: () => isLoading,
    };

    return CHAT_SHORTCUT_DEFINITIONS.flatMap((definition) =>
      definition.variants
        .filter((variant): variant is ChatShortcutVariant & { action: ChatShortcutAction } => Boolean(variant.action))
        .map((variant) => {
          const condition =
            variant.condition === "idle" || variant.condition === "loading"
              ? conditionMap[variant.condition]
              : undefined;
          return {
            key: variant.key ?? (variant.keys ? variant.keys[variant.keys.length - 1] : "") ?? "",
            ctrlKey: variant.ctrlKey,
            altKey: variant.altKey,
            shiftKey: variant.shiftKey,
            metaKey: variant.metaKey,
            allowInEditable: variant.allowInEditable,
            action: actionMap[variant.action],
            condition,
            description: labels[variant.action],
          };
        }),
    );
  }, [
    focusInput,
    stopMessage,
    toggleSendRole,
    scrollToLatest,
    toggleModelSelect,
    jumpToPreviousMessage,
    jumpToNextMessage,
    openMessageNavigation,
    openMessageSearch,
    isLoading,
    t,
  ]);

  useKeyboardShortcuts({
    shortcuts,
    enabled,
  });

  return {
    focusInput,
    stopMessage,
    toggleSendRole,
    scrollToLatest,
    toggleModelSelect,
    jumpToPreviousMessage,
    jumpToNextMessage,
    openMessageNavigation,
    openMessageSearch,
  };
};
