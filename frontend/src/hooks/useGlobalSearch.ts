import { useContext } from "react";
import type { GlobalSearchContextValue } from "@/hooks/globalSearchContext";
import { GlobalSearchContext } from "@/hooks/globalSearchContext";

export type { GlobalSearchContextValue, GlobalSearchTab } from "@/hooks/globalSearchContext";
export const useGlobalSearch = (): GlobalSearchContextValue => {
  const context = useContext(GlobalSearchContext);
  if (!context) throw new Error("useGlobalSearch must be used within GlobalSearchProvider");
  return context;
};

export const useOptionalGlobalSearch = () => useContext(GlobalSearchContext);
