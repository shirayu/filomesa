import { createContext } from "react";

export type GlobalSearchTab = "chat" | "settings";

export interface GlobalSearchContextValue {
  openSearch: (tab?: GlobalSearchTab) => void;
  closeSearch: () => void;
}

export const GlobalSearchContext = createContext<GlobalSearchContextValue | null>(null);
