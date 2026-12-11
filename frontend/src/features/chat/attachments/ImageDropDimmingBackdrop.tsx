import { useLayoutEffect, useState } from "react";

/**
 * Renders a dimming overlay around the currently active image drop target.
 * Placed inline in ImageDropProvider so it can be conditionally mounted only
 * while a drag session is active.
 */
export const ImageDropDimmingBackdrop = () => {
  const [targetRect, setTargetRect] = useState<DOMRect | null>(null);

  useLayoutEffect(() => {
    const updateTargetRect = () => {
      const target = document.querySelector<HTMLElement>('[data-image-drop-target-active="true"]');
      setTargetRect(target?.getBoundingClientRect() ?? null);
    };
    updateTargetRect();
    window.addEventListener("resize", updateTargetRect);
    window.addEventListener("scroll", updateTargetRect, true);
    return () => {
      window.removeEventListener("resize", updateTargetRect);
      window.removeEventListener("scroll", updateTargetRect, true);
    };
  }, []);

  if (!targetRect) return null;
  const panelClass = "fixed z-40 bg-background/70 pointer-events-none";
  return (
    <div data-testid="image-drop-dimming-overlay">
      <div className={panelClass} style={{ inset: 0, bottom: "auto", height: targetRect.top }} />
      <div className={panelClass} style={{ inset: 0, top: targetRect.bottom }} />
      <div
        className={panelClass}
        style={{ left: 0, top: targetRect.top, width: targetRect.left, height: targetRect.height }}
      />
      <div
        className={panelClass}
        style={{ left: targetRect.right, right: 0, top: targetRect.top, height: targetRect.height }}
      />
    </div>
  );
};
