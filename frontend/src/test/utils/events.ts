import type { NavigationInteraction } from "@/types/navigation";

/** Create the minimal navigation interaction accepted by navigation callbacks. */
export const createNavigationInteraction = (preventDefault = () => undefined): NavigationInteraction => ({
  preventDefault,
});
