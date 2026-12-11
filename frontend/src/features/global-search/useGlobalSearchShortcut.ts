import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { GLOBAL_SEARCH_SHORTCUT } from "@/constants/chatShortcuts";
import { useKeyboardShortcuts } from "@/hooks/ui/keyboard/useKeyboardShortcuts";

interface UseGlobalSearchShortcutOptions {
  onOpen: () => void;
}

/**
 * Binds the global search shortcut (Ctrl/Cmd+Shift+F) exactly once, owned by
 * GlobalSearchProvider. Individual hosts (sidebar quick actions, history page) no longer bind
 * their own shortcut; see docs/frontend/architecture/ui.md.
 */
export const useGlobalSearchShortcut = ({ onOpen }: UseGlobalSearchShortcutOptions) => {
  const { t } = useTranslation();
  const shortcuts = useMemo(
    () =>
      GLOBAL_SEARCH_SHORTCUT.variants.map((variant) => ({
        key: variant.key ?? (Array.isArray(variant.keys) ? variant.keys[variant.keys.length - 1] : ""),
        ctrlKey: variant.ctrlKey,
        altKey: variant.altKey,
        shiftKey: variant.shiftKey,
        metaKey: variant.metaKey,
        allowInEditable: variant.allowInEditable,
        action: onOpen,
        description: t(GLOBAL_SEARCH_SHORTCUT.descriptionKey),
      })),
    [onOpen, t],
  );

  useKeyboardShortcuts({
    shortcuts,
    enabled: true,
  });
};
