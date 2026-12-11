import { type ReactNode, useEffect } from "react";

const updateViewportHeight = () => {
  const viewportHeight = window.visualViewport?.height ?? window.innerHeight;
  const rootStyle = document.documentElement.style;
  rootStyle.setProperty("--app-viewport-height", `${viewportHeight}px`);
  rootStyle.setProperty("--modal-viewport-height", `${viewportHeight}px`);
};

export function ViewportContractProvider({ children }: { children: ReactNode }) {
  useEffect(() => {
    const visualViewport = window.visualViewport;
    updateViewportHeight();
    window.addEventListener("resize", updateViewportHeight);
    window.addEventListener("focusin", updateViewportHeight);
    visualViewport?.addEventListener("resize", updateViewportHeight);

    return () => {
      window.removeEventListener("resize", updateViewportHeight);
      window.removeEventListener("focusin", updateViewportHeight);
      visualViewport?.removeEventListener("resize", updateViewportHeight);
    };
  }, []);

  return children;
}
