import { lazy, type ReactNode, Suspense, useCallback, useMemo, useState } from "react";
import { GlobalSearchContext, type GlobalSearchTab } from "@/hooks/globalSearchContext";
import type { GlobalChatSearchPort } from "@/types/globalChatSearch";
import { GlobalChatSearchPortProvider } from "./globalChatSearchPort";
import { useGlobalSearchShortcut } from "./useGlobalSearchShortcut";

const GlobalSearchModal = lazy(() =>
  import("./GlobalSearchModal").then((moduleExports) => ({ default: moduleExports.GlobalSearchModal })),
);

interface GlobalSearchProviderProps {
  children: ReactNode;
  chatSearchPort: GlobalChatSearchPort;
}

/**
 * Owns the single global search modal for the authenticated main shell: mounts the lazy-loaded
 * modal, binds the Ctrl/Cmd+Shift+F shortcut exactly once, and exposes `useGlobalSearch()`.
 * See docs/frontend/architecture/ui.md for the ownership contract.
 */
export const GlobalSearchProvider = ({ children, chatSearchPort }: GlobalSearchProviderProps) => {
  const [open, setOpen] = useState(false);
  const [initialTab, setInitialTab] = useState<GlobalSearchTab>("chat");

  const openSearch = useCallback((tab: GlobalSearchTab = "chat") => {
    setInitialTab(tab);
    setOpen(true);
  }, []);

  useGlobalSearchShortcut({ onOpen: () => openSearch() });

  const closeSearch = useCallback(() => setOpen(false), []);
  const contextValue = useMemo(() => ({ openSearch, closeSearch }), [closeSearch, openSearch]);

  return (
    <GlobalChatSearchPortProvider value={chatSearchPort}>
      <GlobalSearchContext.Provider value={contextValue}>
        {children}
        <Suspense fallback={null}>
          <GlobalSearchModal open={open} onOpenChange={setOpen} initialTab={initialTab} />
        </Suspense>
      </GlobalSearchContext.Provider>
    </GlobalChatSearchPortProvider>
  );
};
