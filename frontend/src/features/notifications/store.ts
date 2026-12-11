import type {
  ChatNotificationScope,
  NotificationEvent,
  NotificationHistoryItem,
  NotificationSource,
} from "@/types/notifications";

export const NOTIFICATION_HISTORY_LIMIT = 50;

export interface NotificationState {
  history: NotificationHistoryItem[];
}

export const createInitialState = (): NotificationState => ({ history: [] });

export type NotificationAction =
  | { type: "record"; event: NotificationEvent; historyMaxItems?: number }
  | { type: "dismiss"; id: string }
  | { type: "clearAll" }
  | { type: "clearRead" }
  | { type: "clearBySource"; source: NotificationSource }
  | { type: "clearByScope"; scope: ChatNotificationScope }
  | { type: "migrateScope"; from: ChatNotificationScope; to: ChatNotificationScope }
  | { type: "markRead"; id: string };

const toHistoryItem = (event: NotificationEvent): NotificationHistoryItem => ({
  id: event.id,
  kind: event.kind,
  level: event.level,
  source: event.source,
  title: event.title,
  message: event.message,
  details: event.details,
  error: event.error,
  createdAt: event.createdAt,
  scope: event.scope,
  read: false,
});

/**
 * The caller (NotificationProvider.notify) already resolves event.id to
 * event.dedupeKey when a dedupeKey is set, so matching on event.dedupeKey
 * here is equivalent to matching on id and keeps this module as the single
 * place that knows about dedupe-by-id semantics.
 */
const recordEvent = (
  state: NotificationState,
  event: NotificationEvent,
  historyMaxItems: number,
): NotificationState => {
  if (event.historyPolicy === "discard") {
    return state;
  }

  const nextItem = toHistoryItem(event);

  if (event.dedupeKey) {
    const existingIndex = state.history.findIndex((item) => item.id === event.dedupeKey);
    if (existingIndex >= 0) {
      const filtered = state.history.filter((item) => item.id !== event.dedupeKey);
      return { history: [nextItem, ...filtered].slice(0, historyMaxItems) };
    }
  }

  return { history: [nextItem, ...state.history].slice(0, historyMaxItems) };
};

export const notificationReducer = (state: NotificationState, action: NotificationAction): NotificationState => {
  switch (action.type) {
    case "record":
      return recordEvent(state, action.event, action.historyMaxItems ?? NOTIFICATION_HISTORY_LIMIT);
    case "dismiss":
      return { history: state.history.filter((item) => item.id !== action.id) };
    case "clearAll":
      return { history: [] };
    case "clearRead":
      return { history: state.history.filter((item) => !item.read) };
    case "clearBySource":
      return { history: state.history.filter((item) => item.source !== action.source) };
    case "clearByScope":
      return { history: state.history.filter((item) => item.scope !== action.scope) };
    case "migrateScope":
      return {
        history: state.history.map((item) => (item.scope === action.from ? { ...item, scope: action.to } : item)),
      };
    case "markRead":
      return {
        history: state.history.map((item) => (item.id === action.id ? { ...item, read: true } : item)),
      };
    default:
      return state;
  }
};
