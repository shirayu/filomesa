import { toast } from "sonner";
import { NOTIFICATION_TOAST_DURATION_MS } from "@/constants/ui";
import type { ChatNotificationScope, NotificationEvent } from "@/types/notifications";

export interface SonnerShowOptions {
  onViewDetails?: (id: string) => void;
  viewDetailsLabel?: string;
}

export interface SonnerAdapter {
  show: (event: NotificationEvent, options?: SonnerShowOptions) => void;
  dismissByScope?: (scope: ChatNotificationScope) => void;
  migrateScope?: (from: ChatNotificationScope, to: ChatNotificationScope) => void;
}

const toastIdsByScope = new Map<string, Set<string>>();

const rememberToast = (event: NotificationEvent, toastKey: string): void => {
  if (!event.scope) return;
  const key = String(event.scope);
  const ids = toastIdsByScope.get(key) ?? new Set<string>();
  ids.add(toastKey);
  toastIdsByScope.set(key, ids);
};

const toastKeyFor = (event: NotificationEvent): string => event.dedupeKey ?? event.id;

const toastIdOptions = (event: NotificationEvent): { id?: string } =>
  event.scope || event.dedupeKey ? { id: toastKeyFor(event) } : {};

const eventDescription = (event: NotificationEvent) => {
  if (event.kind === "operation-failure" || event.kind === "runtime-failure") {
    return undefined;
  }
  return event.details?.detail ?? undefined;
};

const viewDetailsAction = (event: NotificationEvent, options?: SonnerShowOptions) => {
  if ((!event.error && !event.details) || !options?.onViewDetails) {
    return undefined;
  }

  return {
    label: options.viewDetailsLabel ?? "View details",
    onClick: () => options.onViewDetails?.(event.id),
  };
};

export const sonnerAdapter: SonnerAdapter = {
  show: (event, options) => {
    const toastKey = toastKeyFor(event);
    rememberToast(event, toastKey);
    switch (event.level) {
      case "success":
        toast.success(event.message, toastIdOptions(event));
        return;
      case "warning":
        toast.warning(event.message, {
          ...toastIdOptions(event),
          duration: NOTIFICATION_TOAST_DURATION_MS,
          description: eventDescription(event),
          action: viewDetailsAction(event, options),
        });
        return;
      case "error":
        toast.error(event.message, {
          ...toastIdOptions(event),
          duration: NOTIFICATION_TOAST_DURATION_MS,
          description: eventDescription(event),
          action: viewDetailsAction(event, options),
        });
        return;
      default:
        toast.info(event.message, toastIdOptions(event));
    }
  },
  dismissByScope: (scope) => {
    const key = String(scope);
    const ids = toastIdsByScope.get(key);
    ids?.forEach((id) => {
      toast.dismiss(id);
    });
    toastIdsByScope.delete(key);
  },
  migrateScope: (from, to) => {
    const fromKey = String(from);
    const ids = toastIdsByScope.get(fromKey);
    if (!ids) return;
    const toKey = String(to);
    const next = toastIdsByScope.get(toKey) ?? new Set<string>();
    ids.forEach((id) => {
      next.add(id);
    });
    toastIdsByScope.set(toKey, next);
    toastIdsByScope.delete(fromKey);
  },
};
