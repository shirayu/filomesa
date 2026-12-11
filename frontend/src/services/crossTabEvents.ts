import { v4 as uuidv4 } from "uuid";
import { SERVICE_STORAGE_KEYS } from "@/constants/cache";
import {
  CHAT_SESSION_CHANGED_MUTATION,
  CHAT_SESSION_GENERATION_PHASE,
  type ChatSessionChangedMutation,
  type ChatSessionGenerationPhase,
  CROSS_TAB_EVENT_TYPE,
  type CrossTabEvent,
  type CrossTabEventEnvelope,
  type CrossTabEventFor,
  type CrossTabEventHandler,
  type CrossTabEventType,
  isCrossTabEventOfType,
  parseCrossTabEventEnvelope,
  parseStoredCrossTabEnvelope,
} from "@/services/crossTabEvents.contract";
import {
  type CrossTabEventId,
  type CrossTabSourceId,
  parseCrossTabSourceId,
  trustedCrossTabEventId,
  trustedCrossTabSourceId,
} from "@/types/semantic-types.gen";

export type {
  ChatSessionChangedMutation,
  ChatSessionGenerationPhase,
  CrossTabEvent,
  CrossTabEventEnvelope,
  CrossTabEventFor,
  CrossTabEventHandler,
  CrossTabEventType,
};
export {
  CHAT_SESSION_CHANGED_MUTATION,
  CHAT_SESSION_GENERATION_PHASE,
  CROSS_TAB_EVENT_TYPE,
  parseCrossTabEventEnvelope,
};

const CHANNEL_NAME = "app.crossTabEvents";
const CROSS_TAB_EVENT_SEEN_ID_CAPACITY = 256;
const CROSS_TAB_EVENT_ACCEPTED_PAST_WINDOW_MS = 5 * 60 * 1000;
const CROSS_TAB_EVENT_ACCEPTED_FUTURE_SKEW_MS = 60 * 1000;

type BroadcastChannelLike = Pick<BroadcastChannel, "close" | "postMessage"> & {
  onmessage: ((event: MessageEvent<unknown>) => void) | null;
};

const reportError = (error: unknown): void => {
  console.error("Cross-tab event handler failed", error);
};

interface CrossTabEventServiceOptions {
  broadcastChannelFactory?: ((name: string) => BroadcastChannelLike) | null;
  windowRef?: Pick<Window, "addEventListener" | "removeEventListener">;
  localStorageRef?: Pick<Storage, "removeItem" | "setItem">;
  sessionStorageRef?: Pick<Storage, "getItem" | "setItem">;
  now?: () => number;
  randomId?: () => string;
  navigationType?: () => PerformanceNavigationTiming["type"] | null;
}

export interface CrossTabEventService {
  readonly sourceTabId: CrossTabSourceId;
  publish<TEvent extends CrossTabEvent>(event: TEvent): void;
  subscribe<TType extends CrossTabEventType>(type: TType, handler: CrossTabEventHandler<TType>): () => void;
  close(): void;
}

const getDefaultBroadcastChannelFactory = (): ((name: string) => BroadcastChannelLike) | null => {
  if (typeof BroadcastChannel === "undefined") {
    return null;
  }
  return (name: string) => new BroadcastChannel(name);
};

const getDefaultStorage = (storageName: "localStorage" | "sessionStorage"): Storage | undefined => {
  try {
    return globalThis[storageName];
  } catch {
    return undefined;
  }
};

const getDefaultNavigationType = (): PerformanceNavigationTiming["type"] | null => {
  if (typeof performance === "undefined" || typeof performance.getEntriesByType !== "function") {
    return null;
  }
  const [navigation] = performance.getEntriesByType("navigation") as PerformanceNavigationTiming[];
  return navigation?.type ?? null;
};

const createRandomId = (): string => {
  return uuidv4();
};

const createCrossTabEventId = (randomId: () => string): CrossTabEventId => trustedCrossTabEventId(randomId());

const createCrossTabSourceId = (randomId: () => string): CrossTabSourceId => trustedCrossTabSourceId(randomId());

const safeGetSessionStorageItem = (
  sessionStorageRef: CrossTabEventServiceOptions["sessionStorageRef"],
  key: string,
): string | null => {
  try {
    return sessionStorageRef?.getItem(key) ?? null;
  } catch {
    return null;
  }
};

const safeSetSessionStorageItem = (
  sessionStorageRef: CrossTabEventServiceOptions["sessionStorageRef"],
  key: string,
  value: CrossTabSourceId,
): void => {
  try {
    // lint: closed-contract-boundary-exempt - DOM Storage API only accepts raw string values
    sessionStorageRef?.setItem(key, value);
  } catch {
    return;
  }
};

const safePublishStoredEnvelope = (
  localStorageRef: CrossTabEventServiceOptions["localStorageRef"],
  serializedEnvelope: string,
): void => {
  try {
    localStorageRef?.setItem(SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL, serializedEnvelope);
    localStorageRef?.removeItem(SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL);
  } catch {
    return;
  }
};

const getOrCreateSourceTabId = (
  sessionStorageRef: CrossTabEventServiceOptions["sessionStorageRef"],
  randomId: () => string,
  navigationType: () => PerformanceNavigationTiming["type"] | null,
): CrossTabSourceId => {
  const storedTabValue = safeGetSessionStorageItem(sessionStorageRef, SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_TAB_ID);
  const shouldKeepStoredTabValue = storedTabValue !== null && navigationType() === "reload";
  if (shouldKeepStoredTabValue && storedTabValue !== null) {
    try {
      return parseCrossTabSourceId(storedTabValue);
    } catch {
      // Fall through and replace corrupt sessionStorage tab identity.
    }
  }
  const nextTabId = createCrossTabSourceId(randomId);
  safeSetSessionStorageItem(sessionStorageRef, SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_TAB_ID, nextTabId);
  return nextTabId;
};

export const createCrossTabEventService = (options: CrossTabEventServiceOptions = {}): CrossTabEventService => {
  const windowRef = options.windowRef ?? (typeof window === "undefined" ? undefined : window);
  const localStorageRef = options.localStorageRef ?? getDefaultStorage("localStorage");
  const sessionStorageRef = options.sessionStorageRef ?? getDefaultStorage("sessionStorage");
  const now = options.now ?? (() => Date.now());
  const randomId = options.randomId ?? createRandomId;
  const navigationType = options.navigationType ?? getDefaultNavigationType;
  const sourceTabId = getOrCreateSourceTabId(sessionStorageRef, randomId, navigationType);
  const handlers = new Map<CrossTabEventType, Set<CrossTabEventHandler>>();
  const seenCrossTabEventIds: CrossTabEventId[] = [];
  const seenCrossTabEventIdSet = new Set<CrossTabEventId>();
  let isClosed = false;

  const broadcastChannelFactory =
    options.broadcastChannelFactory === undefined
      ? getDefaultBroadcastChannelFactory()
      : options.broadcastChannelFactory;
  let broadcastChannel: BroadcastChannelLike | null = null;
  try {
    broadcastChannel = broadcastChannelFactory?.(CHANNEL_NAME) ?? null;
  } catch {
    // BroadcastChannel is an optional capability; storage remains the fallback.
    broadcastChannel = null;
  }

  const rememberCrossTabEventId = (crossTabEventId: CrossTabEventId): boolean => {
    if (seenCrossTabEventIdSet.has(crossTabEventId)) {
      return false;
    }
    seenCrossTabEventIdSet.add(crossTabEventId);
    seenCrossTabEventIds.push(crossTabEventId);
    while (seenCrossTabEventIds.length > CROSS_TAB_EVENT_SEEN_ID_CAPACITY) {
      const expiredCrossTabEventId = seenCrossTabEventIds.shift();
      if (expiredCrossTabEventId !== undefined) {
        seenCrossTabEventIdSet.delete(expiredCrossTabEventId);
      }
    }
    return true;
  };

  const isFreshEnvelope = (envelope: CrossTabEventEnvelope): boolean => {
    const currentTime = now();
    return (
      envelope.createdAt >= currentTime - CROSS_TAB_EVENT_ACCEPTED_PAST_WINDOW_MS &&
      envelope.createdAt <= currentTime + CROSS_TAB_EVENT_ACCEPTED_FUTURE_SKEW_MS
    );
  };

  const dispatchEnvelope = (envelope: CrossTabEventEnvelope): void => {
    if (
      isClosed ||
      envelope.sourceTabId === sourceTabId ||
      !isFreshEnvelope(envelope) ||
      !rememberCrossTabEventId(envelope.crossTabEventId)
    ) {
      return;
    }
    for (const handler of handlers.get(envelope.type) ?? []) {
      try {
        void Promise.resolve(handler(envelope)).catch(reportError);
      } catch (error) {
        reportError(error);
      }
    }
  };

  const handleStorageEvent = (event: Event): void => {
    if (!(event instanceof StorageEvent) || event.key !== SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL) {
      return;
    }
    const envelope = parseStoredCrossTabEnvelope(event.newValue);
    if (envelope !== null) {
      dispatchEnvelope(envelope);
    }
  };

  if (broadcastChannel !== null) {
    broadcastChannel.onmessage = (event: MessageEvent<unknown>) => {
      const envelope = parseCrossTabEventEnvelope(event.data);
      if (envelope !== null) {
        dispatchEnvelope(envelope);
      }
    };
  } else {
    windowRef?.addEventListener("storage", handleStorageEvent);
  }

  return {
    sourceTabId,
    publish<TEvent extends CrossTabEvent>(event: TEvent): void {
      if (isClosed) {
        return;
      }
      const envelope: CrossTabEventEnvelope<TEvent> = {
        crossTabEventId: createCrossTabEventId(randomId),
        sourceTabId,
        createdAt: now(),
        ...event,
      };
      rememberCrossTabEventId(envelope.crossTabEventId);
      if (broadcastChannel !== null) {
        broadcastChannel.postMessage(envelope);
        return;
      }
      const serialized = JSON.stringify(envelope);
      safePublishStoredEnvelope(localStorageRef, serialized);
    },
    subscribe<TType extends CrossTabEventType>(type: TType, handler: CrossTabEventHandler<TType>): () => void {
      const listener = (event: CrossTabEventEnvelope) => {
        if (isCrossTabEventOfType(event, type)) {
          return handler(event);
        }
      };
      if (!handlers.has(type)) {
        handlers.set(type, new Set());
      }
      const bucket = handlers.get(type);
      bucket?.add(listener);
      return () => {
        bucket?.delete(listener);
        if (bucket?.size === 0) {
          handlers.delete(type);
        }
      };
    },
    close(): void {
      if (isClosed) {
        return;
      }
      isClosed = true;
      handlers.clear();
      if (broadcastChannel !== null) {
        broadcastChannel.close();
      } else {
        windowRef?.removeEventListener("storage", handleStorageEvent);
      }
    },
  };
};
