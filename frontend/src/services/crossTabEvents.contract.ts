import {
  CHAT_SESSION_CHANGED_MUTATION,
  CHAT_SESSION_GENERATION_PHASE,
  type ChatSessionChangedMutation,
  type ChatSessionGenerationPhase,
  CROSS_TAB_EVENT_TYPE,
} from "@/types/api/contracts.gen";
import type {
  CrossTabEventId,
  CrossTabSourceId,
  GenerationEpisodeId,
  SessionId,
  WireModelId,
} from "@/types/semantic-types.gen";
import {
  parseCrossTabEventId,
  parseCrossTabSourceId,
  parseGenerationEpisodeId,
  parseSessionId,
  parseWireModelId,
} from "@/types/semantic-types.gen";

export type { ChatSessionChangedMutation, ChatSessionGenerationPhase };
export { CHAT_SESSION_CHANGED_MUTATION, CHAT_SESSION_GENERATION_PHASE, CROSS_TAB_EVENT_TYPE };

export type CrossTabEvent =
  | { type: typeof CROSS_TAB_EVENT_TYPE.AUTH_LOGIN; payload: Record<string, never> }
  | { type: typeof CROSS_TAB_EVENT_TYPE.AUTH_LOGOUT; payload: Record<string, never> }
  | { type: typeof CROSS_TAB_EVENT_TYPE.AUTH_REFRESHED; payload: Record<string, never> }
  | {
      type: typeof CROSS_TAB_EVENT_TYPE.CHAT_SESSION_CHANGED;
      payload: { sessionId: SessionId; mutation: ChatSessionChangedMutation };
    }
  | { type: typeof CROSS_TAB_EVENT_TYPE.CHAT_SESSION_DELETED; payload: { sessionId: SessionId } }
  | {
      type: typeof CROSS_TAB_EVENT_TYPE.CHAT_SESSION_GENERATION_STATE;
      payload: { sessionId: SessionId; episodeId: GenerationEpisodeId; phase: ChatSessionGenerationPhase };
    }
  | { type: typeof CROSS_TAB_EVENT_TYPE.SETTINGS_CHANGED; payload: Record<string, never> }
  | { type: typeof CROSS_TAB_EVENT_TYPE.MODEL_LEASES_CHANGED; payload: { modelId: WireModelId } };

export type CrossTabEventType = CrossTabEvent["type"];

export type CrossTabEventFor<TType extends CrossTabEventType> = Extract<CrossTabEvent, { type: TType }>;

interface CrossTabEventEnvelopeBase {
  crossTabEventId: CrossTabEventId;
  sourceTabId: CrossTabSourceId;
  createdAt: number;
}
export type CrossTabEventEnvelope<TEvent extends CrossTabEvent = CrossTabEvent> = CrossTabEventEnvelopeBase & TEvent;

export type CrossTabEventHandler<TType extends CrossTabEventType = CrossTabEventType> = (
  event: CrossTabEventEnvelope<CrossTabEventFor<TType>>,
) => void | Promise<void>;

export const isCrossTabEventOfType = <TType extends CrossTabEventType>(
  event: CrossTabEventEnvelope,
  type: TType,
): event is CrossTabEventEnvelope<CrossTabEventFor<TType>> => event.type === type;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const hasOnlyKeys = (value: Record<string, unknown>, keys: readonly string[]): boolean => {
  const allowedKeys = new Set(keys);
  return Object.keys(value).every((key) => allowedKeys.has(key));
};

const isEmptyPayload = (value: unknown): value is Record<string, never> =>
  isRecord(value) && Object.keys(value).length === 0;

const CHAT_SESSION_CHANGED_MUTATIONS: ReadonlySet<string> = new Set(Object.values(CHAT_SESSION_CHANGED_MUTATION));

const isChatSessionChangedMutation = (value: unknown): value is ChatSessionChangedMutation =>
  typeof value === "string" && CHAT_SESSION_CHANGED_MUTATIONS.has(value);

const parseSessionIdPayload = (value: unknown): { sessionId: SessionId } | null => {
  if (!isRecord(value) || !hasOnlyKeys(value, ["sessionId"]) || typeof value.sessionId !== "string") {
    return null;
  }
  try {
    return { sessionId: parseSessionId(value.sessionId) };
  } catch {
    return null;
  }
};

const parseModelLeaseChangedPayload = (value: unknown): { modelId: WireModelId } | null => {
  if (!isRecord(value) || !hasOnlyKeys(value, ["modelId"]) || typeof value.modelId !== "string") {
    return null;
  }
  try {
    return { modelId: parseWireModelId(value.modelId) };
  } catch {
    return null;
  }
};

const parseSessionChangedPayload = (
  value: unknown,
): { sessionId: SessionId; mutation: ChatSessionChangedMutation } | null => {
  if (!isRecord(value) || !hasOnlyKeys(value, ["sessionId", "mutation"]) || typeof value.sessionId !== "string") {
    return null;
  }
  const mutation = value.mutation;
  if (!isChatSessionChangedMutation(mutation)) {
    return null;
  }
  try {
    return { sessionId: parseSessionId(value.sessionId), mutation };
  } catch {
    return null;
  }
};

const CHAT_SESSION_GENERATION_PHASES: ReadonlySet<string> = new Set(Object.values(CHAT_SESSION_GENERATION_PHASE));

const isChatSessionGenerationPhase = (value: unknown): value is ChatSessionGenerationPhase =>
  typeof value === "string" && CHAT_SESSION_GENERATION_PHASES.has(value);

// The payload stays closed to the routing session, the causal episode identity, and the phase.
// It never carries revision, saved values, or other canonical state: receivers treat the event as
// a lossy display hint, not as proof of generation progress.
const parseGenerationStatePayload = (
  value: unknown,
): { sessionId: SessionId; episodeId: GenerationEpisodeId; phase: ChatSessionGenerationPhase } | null => {
  if (
    !isRecord(value) ||
    !hasOnlyKeys(value, ["sessionId", "episodeId", "phase"]) ||
    typeof value.sessionId !== "string" ||
    typeof value.episodeId !== "string"
  ) {
    return null;
  }
  const phase = value.phase;
  if (!isChatSessionGenerationPhase(phase)) {
    return null;
  }
  try {
    return {
      sessionId: parseSessionId(value.sessionId),
      episodeId: parseGenerationEpisodeId(value.episodeId),
      phase,
    };
  } catch {
    return null;
  }
};

const parseCrossTabEvent = (type: unknown, payload: unknown): CrossTabEvent | null => {
  switch (type) {
    case CROSS_TAB_EVENT_TYPE.AUTH_LOGIN:
    case CROSS_TAB_EVENT_TYPE.AUTH_LOGOUT:
    case CROSS_TAB_EVENT_TYPE.AUTH_REFRESHED:
    case CROSS_TAB_EVENT_TYPE.SETTINGS_CHANGED:
      return isEmptyPayload(payload) ? { type, payload } : null;
    case CROSS_TAB_EVENT_TYPE.CHAT_SESSION_CHANGED: {
      const sessionChangedPayload = parseSessionChangedPayload(payload);
      return sessionChangedPayload === null ? null : { type, payload: sessionChangedPayload };
    }
    case CROSS_TAB_EVENT_TYPE.CHAT_SESSION_DELETED: {
      const sessionIdPayload = parseSessionIdPayload(payload);
      return sessionIdPayload === null ? null : { type, payload: sessionIdPayload };
    }
    case CROSS_TAB_EVENT_TYPE.CHAT_SESSION_GENERATION_STATE: {
      const generationStatePayload = parseGenerationStatePayload(payload);
      return generationStatePayload === null ? null : { type, payload: generationStatePayload };
    }
    case CROSS_TAB_EVENT_TYPE.MODEL_LEASES_CHANGED: {
      const modelLeaseChangedPayload = parseModelLeaseChangedPayload(payload);
      return modelLeaseChangedPayload === null ? null : { type, payload: modelLeaseChangedPayload };
    }
    default:
      return null;
  }
};

export const parseCrossTabEventEnvelope = (value: unknown): CrossTabEventEnvelope | null => {
  if (!isRecord(value)) {
    return null;
  }
  const rawCrossTabEventValue = value.crossTabEventId;
  const rawSourceTabValue = value.sourceTabId;
  const { type, createdAt, payload } = value;
  const event = parseCrossTabEvent(type, payload);
  if (
    typeof rawCrossTabEventValue !== "string" ||
    typeof rawSourceTabValue !== "string" ||
    typeof type !== "string" ||
    typeof createdAt !== "number" ||
    !Number.isFinite(createdAt) ||
    event === null
  ) {
    return null;
  }
  try {
    return {
      crossTabEventId: parseCrossTabEventId(rawCrossTabEventValue),
      sourceTabId: parseCrossTabSourceId(rawSourceTabValue),
      createdAt,
      ...event,
    };
  } catch {
    return null;
  }
};

export const parseStoredCrossTabEnvelope = (value: string | null): CrossTabEventEnvelope | null => {
  if (value === null) {
    return null;
  }
  try {
    return parseCrossTabEventEnvelope(JSON.parse(value));
  } catch {
    return null;
  }
};
