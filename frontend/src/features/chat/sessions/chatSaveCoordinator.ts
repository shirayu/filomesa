import type { ChatSessionResponse, TerminalActionSettlement } from "@/types/api/types.gen";
import { parseSessionRevision, type SessionId, type SessionRevision } from "@/types/semantic-types.gen";
import {
  areRemotePresentationIdentitiesEqual,
  type RemotePresentationIdentity,
} from "../facade/remotePresentationContract";
import type { SessionMutationGateClosedContext } from "./chatSaveCoordinator.gate";
import {
  closeGate,
  isSessionMutationGateClosed,
  isSessionRevisionConflictError,
  reopenGate,
  requireGateOpen,
  resetSessionMutationGateForTest,
} from "./chatSaveCoordinator.gate";
import { enqueuePersistedSessionTask, resetPersistedMutationQueueForTest } from "./chatSaveCoordinator.queue";
import type { RuntimeHistoryApplyContext } from "./runtimeHistoryApplyOwner";
import { isExactAppliedAck, type ReconciliationAckResult } from "./runtimeReconciliationFacade.ack";

export type { SessionMutationAvailability } from "./chatSaveCoordinator.gate";
export {
  getSessionMutationAvailabilitySnapshot,
  isSessionMutationGateClosed,
  isSessionRevisionConflictError,
  registerSessionMutationGateClosedListener,
  SESSION_MUTATION_AVAILABILITY,
  type SessionMutationGateClosedContext,
  SessionMutationGateClosedError,
  subscribeSessionMutationAvailability,
  waitForSessionMutationGateCloseEffects,
} from "./chatSaveCoordinator.gate";
export {
  isPersistedMutationInFlight,
  PersistedMutationGateClosedError,
  waitForPersistedMutationIdle,
} from "./chatSaveCoordinator.queue";
export { runSerializedChatSave } from "./chatSerializedSaveQueue";

import { resetSerializedChatSaveQueueForTest } from "./chatSerializedSaveQueue";

type RecoverRevisionOperation = () => Promise<SessionRevision | null | undefined>;
type RecoverStreamErrorOperation = (error: unknown) => Promise<SessionRevision | null | undefined | false>;

const revisions = new Map<SessionId, SessionRevision>();

export class ChatSessionRevisionUnknownError extends Error {
  constructor(sessionId: SessionId) {
    super(`Chat session revision is unknown for ${sessionId}`);
    this.name = "ChatSessionRevisionUnknownError";
  }
}

const commitSessionRevision = (sessionId: SessionId, revision: SessionRevision | null | undefined): void => {
  if (revision === null || revision === undefined) {
    return;
  }
  // While the gate is closed, only a settled runtime history accepted apply
  // (commitAcceptedApplyRevision, which bypasses this function) may commit a revision; a plain
  // metadata/mutation/stream response must never do so (revision freshness contract).
  if (isSessionMutationGateClosed(sessionId)) {
    return;
  }
  const current = revisions.get(sessionId);
  if (current !== undefined && revision < current) {
    return;
  }
  revisions.set(sessionId, revision);
};

const commitRecoveredSessionRevision = (sessionId: SessionId, revision: SessionRevision | null | undefined): void => {
  if (revision === null || revision === undefined) {
    revisions.delete(sessionId);
    return;
  }
  commitSessionRevision(sessionId, revision);
};

const commitResponseRevision = (session: ChatSessionResponse | null | undefined): void => {
  if (!session) {
    return;
  }
  commitSessionRevision(session.id, session.revision);
};

export const commitRevisionFromMutationResponse = (session: ChatSessionResponse | null | undefined): void => {
  commitResponseRevision(session);
};

export const commitRevisionFromMutationResult = (
  sessionId: SessionId,
  revision: SessionRevision | null | undefined,
): void => {
  commitSessionRevision(sessionId, revision);
};

export const commitRevisionFromCreateResponse = (session: ChatSessionResponse | null | undefined): void => {
  commitResponseRevision(session);
};

export const commitRevisionFromStreamMetadata = (
  sessionId: SessionId,
  revision: SessionRevision | null | undefined,
): void => {
  commitSessionRevision(sessionId, revision);
};

export const commitRevisionFromStopSettlement = (settlement: TerminalActionSettlement): void => {
  commitSessionRevision(settlement.session_id, settlement.revision);
};

export const invalidateSessionRevision = (sessionId: SessionId): void => {
  revisions.delete(sessionId);
};

export const getExpectedSessionRevision = (sessionId: SessionId): SessionRevision => {
  const revision = revisions.get(sessionId);
  if (revision === undefined) {
    throw new ChatSessionRevisionUnknownError(sessionId);
  }
  return revision;
};

/**
 * Unknowns the session revision and closes its persisted mutation gate in the same call, for a
 * cross-tab change hint or a 409 conflict. Only `commitAcceptedApplyRevision` reopens the gate; a
 * simple metadata/query response must never do so (revision freshness contract). Notifies listeners so the
 * presentation layer can start the targeted canonical recovery that is the only way to reopen it.
 */
export const closeSessionMutationGate = (sessionId: SessionId, context?: SessionMutationGateClosedContext): void => {
  revisions.delete(sessionId);
  closeGate(sessionId, context);
};

/**
 * Commits the revision recovered by a settled runtime history accepted apply and reopens the
 * session's persisted mutation gate. This is the only reopening path; failures, stale completions,
 * and unsafe-local-state outcomes must not call this.
 */
export const commitAcceptedApplyRevision = (sessionId: SessionId, revision: SessionRevision): void => {
  reopenGate(sessionId);
  commitSessionRevision(sessionId, revision);
};

export class ExactAcceptedApplyRevisionMismatchError extends Error {
  constructor() {
    super("commitExactAcceptedApplyRevision: identity does not match the apply owner's context exactly");
    this.name = "ExactAcceptedApplyRevisionMismatchError";
  }
}

/**
 * The shared exact-acceptance port for Task 01-04's closed accepted-apply caller set
 * (`source-inventory.md` A-01..A-05). It commits the revision and reopens the gate only when the
 * caller's own settled identity matches the exact `RuntimeHistoryApplyContext` the reconciliation
 * facade created for this attempt; a mismatch is a caller bug, not a recoverable non-effect, and
 * throws instead of silently committing an unproven identity or a stale generation.
 */
export const commitExactAcceptedApplyRevision = (
  ack: ReconciliationAckResult,
  context: RuntimeHistoryApplyContext,
  identity: RemotePresentationIdentity,
): void => {
  if (!isExactAppliedAck(ack, context) || !areRemotePresentationIdentitiesEqual(identity, context.settledIdentity)) {
    throw new ExactAcceptedApplyRevisionMismatchError();
  }
  commitAcceptedApplyRevision(identity.session, identity.revision);
};

const recoverExpectedSessionRevision = async (
  sessionId: SessionId,
  recoverRevisionOnUnknown?: RecoverRevisionOperation,
): Promise<SessionRevision> => {
  requireGateOpen(sessionId);
  try {
    return getExpectedSessionRevision(sessionId);
  } catch (error) {
    if (!(error instanceof ChatSessionRevisionUnknownError) || !recoverRevisionOnUnknown) {
      throw error;
    }
  }

  commitSessionRevision(sessionId, await recoverRevisionOnUnknown());
  return getExpectedSessionRevision(sessionId);
};

const recoverStreamStartRevision = async (sessionId: SessionId, recover?: RecoverRevisionOperation): Promise<void> => {
  requireGateOpen(sessionId);
  if (!recover) {
    return;
  }
  try {
    commitRecoveredSessionRevision(sessionId, await recover());
  } catch (error) {
    revisions.delete(sessionId);
    throw error;
  }
};

const recoverStreamErrorRevision = async (
  sessionId: SessionId,
  error: unknown,
  recoverAfterError?: RecoverStreamErrorOperation,
): Promise<void> => {
  if (!recoverAfterError) {
    return;
  }
  try {
    const revision = await recoverAfterError(error);
    if (revision !== false) {
      commitRecoveredSessionRevision(sessionId, revision);
    }
  } catch {
    revisions.delete(sessionId);
  }
};

export const runPersistedSessionMutation = <T>(
  sessionId: SessionId,
  operation: (expectedRevision: SessionRevision) => Promise<T>,
  commitResult?: (result: T) => void,
  options?: { recoverRevisionOnUnknown?: RecoverRevisionOperation },
): Promise<T> => {
  return enqueuePersistedSessionTask(sessionId, async () => {
    const expectedRevision = await recoverExpectedSessionRevision(sessionId, options?.recoverRevisionOnUnknown);
    try {
      const result = await operation(expectedRevision);
      commitResult?.(result);
      return result;
    } catch (error) {
      // A 409 unknowns the revision, closes the gate, and starts a targeted canonical recovery, all
      // as one result (revision freshness contract); the rejected mutation is never auto-retried here.
      if (isSessionRevisionConflictError(error)) {
        closeSessionMutationGate(sessionId);
      }
      throw error;
    }
  });
};

export const runPersistedSessionStreamStart = <T>(
  sessionId: SessionId,
  operation: (expectedRevision: SessionRevision) => Promise<T>,
  recover?: () => Promise<SessionRevision | null | undefined>,
  recoverAfterError?: RecoverStreamErrorOperation,
): Promise<T> =>
  enqueuePersistedSessionTask(sessionId, async () => {
    await recoverStreamStartRevision(sessionId, recover);
    try {
      return await operation(getExpectedSessionRevision(sessionId));
    } catch (error) {
      // A 409 unknowns the revision, closes the gate, and starts a targeted canonical recovery, all
      // as one result (revision freshness contract); the rejected mutation is never auto-retried here. This
      // overrides whatever recoverStreamErrorRevision does with a metadata-sourced value below, so
      // the gate can only be reopened by a settled runtime history accepted apply afterwards.
      if (isSessionRevisionConflictError(error)) {
        closeSessionMutationGate(sessionId);
        throw error;
      }
      await recoverStreamErrorRevision(sessionId, error, recoverAfterError);
      throw error;
    }
  });

export const registerSessionRevisionRecovery = (
  sessionId: SessionId,
  recover: () => Promise<SessionRevision | null | undefined>,
): Promise<void> =>
  enqueuePersistedSessionTask(sessionId, async () => {
    let revision: SessionRevision | null | undefined;
    try {
      revision = await recover();
    } catch (error) {
      revisions.delete(sessionId);
      throw error;
    }
    commitRecoveredSessionRevision(sessionId, revision);
    getExpectedSessionRevision(sessionId);
  });

export const seedSessionRevisionForTest = (sessionId: SessionId, rawValue: number | null | undefined): void => {
  if (import.meta.env.MODE !== "test") {
    throw new Error("seedSessionRevisionForTest is only available in tests");
  }
  commitSessionRevision(sessionId, rawValue == null ? rawValue : parseSessionRevision(rawValue));
};

export const resetChatSaveCoordinatorForTest = (): void => {
  resetPersistedMutationQueueForTest();
  revisions.clear();
  resetSessionMutationGateForTest();
  resetSerializedChatSaveQueueForTest();
};
