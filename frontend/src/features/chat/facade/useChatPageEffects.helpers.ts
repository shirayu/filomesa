import { type ActivityLogEntry, WORKFLOW_ACTIVITY_LOG_SCHEMA_VERSION } from "@/features/chat/activityLog/types";
import type { WorkflowInteractionState } from "@/features/chat/automation/runtime";
import type { SessionOpenedTriggerEvent, WorkflowUiActionTriggerEvent } from "@/features/chat/automation/types";
import { makeMessageKey } from "@/features/chat/messages/components/messageItemUtils";
import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import { createTemporaryMessageId, type Message } from "@/types/chat";
import { CLIENT_ERROR_CODE, type OperationError, parseErrorCode } from "@/types/errors";
import type { MessageId, SessionId, WorkflowId } from "@/types/semantic-types.gen";
import type { JsonObject, JsonValue } from "@/types/workflow/types.gen";

export const synchronizeCanonicalMessages = (
  savedMessages: ChatMessageResponse[] | undefined,
  allMessages: Message[],
  applyCanonicalMessage: (optimisticId: MessageId, message: ChatMessageResponse) => void,
) => {
  if (!savedMessages) {
    return;
  }

  const savedByKey = new Map<string, ChatMessageResponse[]>();
  for (const saved of savedMessages) {
    const key = makeMessageKey(saved);
    const bucket = savedByKey.get(key) ?? [];
    bucket.push(saved);
    savedByKey.set(key, bucket);
  }

  for (const frontend of allMessages) {
    if (!frontend.id) {
      continue;
    }

    const key = makeMessageKey(frontend);
    const savedCandidates = savedByKey.get(key);
    if (savedCandidates?.length !== 1) {
      continue;
    }

    const matchedSaved = savedCandidates[0];
    if (matchedSaved?.id) {
      applyCanonicalMessage(frontend.id, matchedSaved);
    }
  }
};
const shouldUsePreservedActiveId = (
  messages: ChatMessageResponse[],
  preservedId: MessageId | null | undefined,
): boolean => {
  if (!preservedId) {
    return false;
  }

  const hasTarget = messages.some((message) => message.id === preservedId);
  if (!hasTarget) {
    return false;
  }

  const hasChild = messages.some((message) => message.parent_chat_message_id === preservedId);
  return !hasChild;
};
// Which of loadHistoryWithPreferredActiveId's branches actually selected the active message.
// Callers that gate a side effect on "did preferLatestLeaf apply" must check for "latest-leaf"
// here rather than re-deriving it from their own preferLatestLeaf input, since a
// higher-priority branch (pending-delete) can win even when preferLatestLeaf was true.
export type HistoryActiveSelectionResult =
  | "pending-delete"
  | "canonical-selection"
  | "terminal-selection"
  | "latest-leaf"
  | "preserved-active"
  | "default-latest";

export interface HistoryActiveSelectionOptions {
  preferLatestLeaf?: boolean;
  terminalActiveMessageId?: MessageId | null;
  canonicalActiveMessageId?: MessageId | null;
}

const hasMessage = (messages: ChatMessageResponse[], messageId: MessageId): boolean =>
  messages.some((message) => message.id === messageId);

export const loadHistoryWithPreferredActiveId = (
  messages: ChatMessageResponse[],
  loadChatHistory: (messages: ChatMessageResponse[], activeId?: MessageId | null) => void,
  pendingActiveMessageIdAfterDeleteRef: React.RefObject<MessageId | null | undefined>,
  preservedActiveMessageIdRef: React.RefObject<MessageId | null | undefined>,
  options: HistoryActiveSelectionOptions = {},
): HistoryActiveSelectionResult => {
  // Deletion intent is highest priority. Once consumed, clear both refs to avoid stale preserved-id replay.
  const pendingId = pendingActiveMessageIdAfterDeleteRef.current;
  if (pendingId !== undefined) {
    loadChatHistory(messages, pendingId);
    pendingActiveMessageIdAfterDeleteRef.current = undefined;
    preservedActiveMessageIdRef.current = undefined;
    return "pending-delete";
  }
  if (options.canonicalActiveMessageId !== undefined) {
    loadChatHistory(messages, options.canonicalActiveMessageId);
    preservedActiveMessageIdRef.current = undefined;
    return "canonical-selection";
  }
  const terminalActiveMessageId = options.terminalActiveMessageId;
  if (terminalActiveMessageId && hasMessage(messages, terminalActiveMessageId)) {
    loadChatHistory(messages, terminalActiveMessageId);
    preservedActiveMessageIdRef.current = undefined;
    return "terminal-selection";
  }
  // After the presentation owner accepts a cross-tab graph, select its latest leaf instead of
  // re-anchoring on a same-tab preserved id. Sibling replacement is held pending before this
  // helper is reached unless another same-tab intent owns the load.
  if (options.preferLatestLeaf) {
    loadChatHistory(messages, null);
    preservedActiveMessageIdRef.current = undefined;
    return "latest-leaf";
  }
  const preservedId = preservedActiveMessageIdRef.current;
  if (preservedId !== undefined) {
    if (shouldUsePreservedActiveId(messages, preservedId)) {
      loadChatHistory(messages, preservedId);
    } else {
      loadChatHistory(messages);
    }
    preservedActiveMessageIdRef.current = undefined;
    return "preserved-active";
  }

  loadChatHistory(messages);
  return "default-latest";
};

/**
 * Closed vocabulary for a session-id transition: "stable" (no change, including undefined→undefined),
 * "promote" (undefined→id: a new/temp session's first successful autosave assigning its identity, not
 * a switch away from another session), or "switch" (any other value change, including id→undefined and
 * changes between two known ids).
 */
export type SessionIdentityTransition = "stable" | "promote" | "switch";

export const classifySessionIdentityTransition = (
  prevSessionId: SessionId | undefined,
  nextSessionId: SessionId | undefined,
): SessionIdentityTransition => {
  if (prevSessionId === nextSessionId) {
    return "stable";
  }
  if (prevSessionId === undefined && nextSessionId !== undefined) {
    return "promote";
  }
  return "switch";
};

/**
 * Owned by `useChatPageEffects` (updated in `useChatPageEffects.session.ts` alongside
 * `resetSessionScopedUiState`) and read by `useChatSessionLifecycle` to derive presentation status.
 * Kept as a single shared ref so both sides read/write the same episode instead of independently
 * re-deriving it from separately-timed refs.
 */
export interface SessionIdentityState {
  previousSessionId: SessionId | undefined;
  /** Set to the new id on an undefined -> id transition; cleared once that id's sync mark is observed. */
  promotingSessionId: SessionId | undefined;
}

export const createSessionIdentityState = (initialSessionId: SessionId | undefined): SessionIdentityState => ({
  previousSessionId: initialSessionId,
  promotingSessionId: undefined,
});

export const resetSessionScopedUiState = (
  nextSessionId: SessionId | undefined,
  sessionIdentityStateRef: React.RefObject<SessionIdentityState>,
  clearActivityLogsRef: React.RefObject<() => void>,
  clearErrorRef: React.RefObject<() => void>,
  clearWorkflowInteractionsRef: React.RefObject<() => void>,
  loggedErrorRef: React.RefObject<OperationError | null>,
) => {
  const state = sessionIdentityStateRef.current;
  const transition = classifySessionIdentityTransition(state.previousSessionId, nextSessionId);
  if (transition === "stable") {
    return;
  }

  clearActivityLogsRef.current();
  clearErrorRef.current();
  // Only clear interactions when switching between two known sessions (or id → undefined).
  // undefined → id (promote) is a first-save assignment, not a session switch, so
  // stream_finished interactions (e.g. reply suggestions) must be preserved.
  if (transition === "switch") {
    clearWorkflowInteractionsRef.current();
  }
  loggedErrorRef.current = null;
  state.previousSessionId = nextSessionId;
  state.promotingSessionId = transition === "promote" ? nextSessionId : undefined;
};

export const buildErrorActivityLogEntry = (error: OperationError): Extract<ActivityLogEntry, { kind: "error" }> => {
  const isChatRequestValidation = error.code === CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION;
  return {
    kind: "error",
    id: createTemporaryMessageId(),
    timestamp: new Date().toISOString(),
    source: error.source === "workflow" ? "client" : error.source,
    message: error.message,
    errorName: parseErrorCode(error.code) ?? CHAT_ERROR_CODE.GENERAL,
    ...(isChatRequestValidation
      ? {
          clientErrorCode: CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION,
          ...(error.safeDetail !== undefined ? { safeDetail: error.safeDetail } : {}),
        }
      : { context: error.context }),
  };
};

const toJsonValue = (value: unknown): JsonValue => {
  if (value === null || typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return value;
  }

  if (Array.isArray(value)) {
    return value.map((item) => toJsonValue(item));
  }

  if (typeof value === "object" && value !== null) {
    const result: JsonObject = {};
    for (const [key, item] of Object.entries(value)) {
      result[key] = toJsonValue(item);
    }
    return result;
  }

  return String(value);
};

const toJsonObject = (value: unknown): JsonObject => {
  const converted = toJsonValue(value);
  if (typeof converted === "object" && converted !== null && !Array.isArray(converted)) {
    return converted;
  }
  return {};
};
export const buildWorkflowInteractionActivityLogEntry = (args: {
  trigger: SessionOpenedTriggerEvent["trigger"] | WorkflowUiActionTriggerEvent["trigger"];
  event: SessionOpenedTriggerEvent["event"] | WorkflowUiActionTriggerEvent["event"];
  selectedWorkflowIds: WorkflowId[];
  trace: Extract<ActivityLogEntry, { kind: "workflow_interaction" }>["trace"];
  interactionStates: WorkflowInteractionState[];
}): Extract<ActivityLogEntry, { kind: "workflow_interaction" }> => {
  const { event, interactionStates, trace, trigger } = args;
  return {
    kind: "workflow_interaction",
    id: createTemporaryMessageId(),
    schema_version: WORKFLOW_ACTIVITY_LOG_SCHEMA_VERSION,
    timestamp: new Date().toISOString(),
    trigger,
    event: toJsonObject(event),
    selectedWorkflowIds: args.selectedWorkflowIds,
    trace,
    interactionStates,
  };
};
