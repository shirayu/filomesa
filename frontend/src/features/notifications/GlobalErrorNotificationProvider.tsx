import { Component, type ErrorInfo, type ReactNode, useCallback, useEffect } from "react";
import { useTranslation } from "react-i18next";
import { VIEWPORT_LAYOUT } from "@/components/layout/layout-tokens";
import { useNotificationActions } from "./NotificationProvider";
import { isErrorAlreadyReported } from "./reportedErrorRegistry";
import { createRuntimeErrorNotification, isBenignResizeObserverLoopError } from "./runtimeErrorNotification";

interface RuntimeErrorBoundaryProps {
  children: ReactNode;
  fallbackMessage: string;
  onRuntimeError: (error: Error, errorInfo: ErrorInfo) => void;
}

interface RuntimeErrorBoundaryState {
  hasError: boolean;
}

const resourceLoadError = (target: EventTarget | null): Error | null => {
  if (!(target instanceof HTMLElement)) {
    return null;
  }
  const source = target.getAttribute("src") ?? target.getAttribute("href") ?? undefined;
  return new Error(`Failed to load resource: ${target.tagName.toLowerCase()}${source ? ` (${source})` : ""}`);
};

class RuntimeErrorBoundary extends Component<RuntimeErrorBoundaryProps, RuntimeErrorBoundaryState> {
  state: RuntimeErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): RuntimeErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    this.props.onRuntimeError(error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div role="alert" className={`${VIEWPORT_LAYOUT.minimum} bg-background p-6 text-foreground`}>
          {this.props.fallbackMessage}
        </div>
      );
    }

    return this.props.children;
  }
}

export const GlobalErrorNotificationProvider = ({ children }: { children: ReactNode }) => {
  const { t } = useTranslation();
  const { notify } = useNotificationActions();

  const notifyRuntimeError = useCallback(
    (input: Parameters<typeof createRuntimeErrorNotification>[0]) => {
      notify(createRuntimeErrorNotification(input, t));
    },
    [notify, t],
  );

  useEffect(() => {
    const handleError = (event: Event) => {
      const resourceError = resourceLoadError(event.target);
      if (resourceError !== null) {
        notifyRuntimeError({
          kind: "global-error",
          reason: resourceError,
          eventType: "resource-error",
        });
        return;
      }

      if (!(event instanceof ErrorEvent)) {
        return;
      }
      const errorEvent = event;
      const reason = errorEvent.error ?? errorEvent.message;
      if (isBenignResizeObserverLoopError(reason)) {
        event.preventDefault();
        return;
      }

      notifyRuntimeError({
        kind: "global-error",
        reason,
        filename: errorEvent.filename,
        lineno: errorEvent.lineno,
        colno: errorEvent.colno,
        eventType: errorEvent.type,
      });
    };

    const handleUnhandledRejection = (event: PromiseRejectionEvent) => {
      if (isErrorAlreadyReported(event.reason)) {
        return;
      }

      notifyRuntimeError({
        kind: "unhandledrejection",
        reason: event.reason,
        eventType: event.type,
      });
    };

    // Resource load errors (img/script/link) don't bubble, so capture is required to observe them at window level.
    window.addEventListener("error", handleError, { capture: true });
    window.addEventListener("unhandledrejection", handleUnhandledRejection);

    return () => {
      window.removeEventListener("error", handleError, { capture: true });
      window.removeEventListener("unhandledrejection", handleUnhandledRejection);
    };
  }, [notifyRuntimeError]);

  const handleRenderError = useCallback(
    (error: Error, errorInfo: ErrorInfo) => {
      notifyRuntimeError({
        kind: "render",
        reason: error,
        componentStack: errorInfo.componentStack,
      });
    },
    [notifyRuntimeError],
  );

  return (
    <RuntimeErrorBoundary fallbackMessage={t("notifications.runtime.fallback")} onRuntimeError={handleRenderError}>
      {children}
    </RuntimeErrorBoundary>
  );
};
