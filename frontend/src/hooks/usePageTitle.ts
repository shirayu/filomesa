import { useEffect } from "react";

/**
 * Custom hook to manage browser page title
 * @param title - The page title to set
 */
export const usePageTitle = (title: string) => {
  useEffect(() => {
    // Intentionally no unmount cleanup: resetting document.title on unmount
    // causes a visible flash to the default title during page transitions,
    // since the next page's usePageTitle call overwrites it anyway.
    if (title) {
      document.title = title;
    }
  }, [title]);
};
