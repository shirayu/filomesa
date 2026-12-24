import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLatestRef } from "@/hooks/useLatestRef";

type PendingLeaveKind = "manual" | "programmatic" | "link" | "history-pop";

type PendingLeave = {
  kind: PendingLeaveKind;
  action?: () => void;
};

interface UseNavigationLeaveGuardOptions {
  enabled: boolean;
  beforeUnload?: boolean;
  interceptLinks?: boolean;
  interceptHistory?: boolean;
  priority?: number;
  shouldBlockBeforeUnload?: () => boolean;
}

const guardHistoryStateKey = "__navigationLeaveGuard";
let guardRegistrationOrder = 0;
const activeGuards = new Map<symbol, { priority: number; order: number }>();

const isTopGuard = (id: symbol) => {
  const current = activeGuards.get(id);
  if (!current) return false;

  for (const guard of activeGuards.values()) {
    if (guard.priority > current.priority) return false;
    if (guard.priority === current.priority && guard.order > current.order) return false;
  }
  return true;
};

const navigationAnchorFromEvent = (event: MouseEvent): HTMLAnchorElement | null => {
  const target = event.target instanceof Element ? event.target.closest("a[href]") : null;
  if (!(target instanceof HTMLAnchorElement)) return null;
  if (target.target && target.target !== "_self") return null;
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return null;
  if (target.origin !== window.location.origin) return null;
  if (target.href === window.location.href) return null;
  return target;
};

/**
 * Shared transport for leave confirmations. Feature owners decide what "dirty"
 * means and what confirmation does; this hook only captures navigation attempts
 * and replays the pending navigation after the feature confirms.
 */
export const useNavigationLeaveGuard = ({
  enabled,
  beforeUnload = false,
  interceptLinks = true,
  interceptHistory = true,
  priority = 0,
  shouldBlockBeforeUnload,
}: UseNavigationLeaveGuardOptions) => {
  const [isLeaveConfirmationOpen, setIsLeaveConfirmationOpen] = useState(false);
  const guardIdRef = useRef(Symbol("navigation-leave-guard"));
  const pendingLeaveRef = useRef<PendingLeave | null>(null);
  const suppressNextClickRef = useRef(false);
  const suppressNextPopRef = useRef(false);
  const historyGuardArmedRef = useRef(false);
  const enabledRef = useLatestRef(enabled);
  const shouldBlockBeforeUnloadRef = useLatestRef(shouldBlockBeforeUnload);

  useEffect(() => {
    if (!enabled) return;

    const guardId = guardIdRef.current;
    activeGuards.set(guardId, { priority, order: guardRegistrationOrder++ });
    return () => {
      activeGuards.delete(guardId);
    };
  }, [enabled, priority]);

  useEffect(() => {
    if (!enabled || !beforeUnload) return;

    const handleBeforeUnload = (event: BeforeUnloadEvent) => {
      if (shouldBlockBeforeUnloadRef.current && !shouldBlockBeforeUnloadRef.current()) {
        return;
      }
      event.preventDefault();
      event.returnValue = "";
    };

    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => {
      window.removeEventListener("beforeunload", handleBeforeUnload);
    };
  }, [beforeUnload, enabled, shouldBlockBeforeUnloadRef]);

  const openConfirmation = useCallback((pendingLeave: PendingLeave) => {
    pendingLeaveRef.current = pendingLeave;
    setIsLeaveConfirmationOpen(true);
  }, []);

  const requestLeave = useCallback(
    (action?: () => void) => {
      if (!enabledRef.current) {
        action?.();
        return;
      }
      openConfirmation({ kind: action ? "programmatic" : "manual", action });
    },
    [openConfirmation, enabledRef],
  );

  useEffect(() => {
    if (!enabled || !interceptLinks) return;

    const handleDocumentClick = (event: MouseEvent) => {
      if (!isTopGuard(guardIdRef.current)) return;

      if (suppressNextClickRef.current) {
        suppressNextClickRef.current = false;
        return;
      }

      const target = navigationAnchorFromEvent(event);
      if (!target) return;

      event.preventDefault();
      event.stopPropagation();
      event.stopImmediatePropagation();
      openConfirmation({
        kind: "link",
        action: () => {
          suppressNextClickRef.current = true;
          target.click();
        },
      });
    };

    document.addEventListener("click", handleDocumentClick, true);
    return () => {
      document.removeEventListener("click", handleDocumentClick, true);
    };
  }, [enabled, interceptLinks, openConfirmation]);

  useEffect(() => {
    if (!enabled || !interceptHistory) return;

    window.history.pushState(
      { ...(window.history.state ?? {}), [guardHistoryStateKey]: true },
      "",
      window.location.href,
    );
    historyGuardArmedRef.current = true;

    const handlePopState = () => {
      if (suppressNextPopRef.current) {
        suppressNextPopRef.current = false;
        return;
      }
      if (!enabledRef.current || !isTopGuard(guardIdRef.current)) return;

      historyGuardArmedRef.current = false;
      openConfirmation({ kind: "history-pop", action: () => window.history.back() });
    };

    window.addEventListener("popstate", handlePopState);
    return () => {
      window.removeEventListener("popstate", handlePopState);
      historyGuardArmedRef.current = false;
    };
  }, [enabled, interceptHistory, openConfirmation, enabledRef]);

  const proceedWithLeave = useCallback((action: () => void) => {
    if (historyGuardArmedRef.current && window.history.state?.[guardHistoryStateKey]) {
      suppressNextPopRef.current = true;
      historyGuardArmedRef.current = false;
      window.history.back();
      // lint: timer-lifecycle-exempt - the leave action must still run after unmount, so it cannot use the unmount-cancelling useTimeoutScheduler
      window.setTimeout(action, 0);
      return;
    }
    action();
  }, []);

  const confirmLeave = useCallback(
    (beforeLeave?: () => void) => {
      const pendingLeave = pendingLeaveRef.current;
      pendingLeaveRef.current = null;
      setIsLeaveConfirmationOpen(false);
      beforeLeave?.();

      if (!pendingLeave?.action) return;
      if (pendingLeave.kind === "history-pop") {
        pendingLeave.action();
        return;
      }
      proceedWithLeave(pendingLeave.action);
    },
    [proceedWithLeave],
  );

  const cancelLeave = useCallback(() => {
    if (pendingLeaveRef.current?.kind === "history-pop") {
      window.history.pushState(
        { ...(window.history.state ?? {}), [guardHistoryStateKey]: true },
        "",
        window.location.href,
      );
      historyGuardArmedRef.current = true;
    }
    pendingLeaveRef.current = null;
    setIsLeaveConfirmationOpen(false);
  }, []);

  return useMemo(
    () => ({
      isLeaveConfirmationOpen,
      requestLeave,
      confirmLeave,
      cancelLeave,
    }),
    [cancelLeave, confirmLeave, isLeaveConfirmationOpen, requestLeave],
  );
};
