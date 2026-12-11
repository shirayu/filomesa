import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  buildMessageId,
  buildReconciliationEpisodeGeneration,
  buildSessionId,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import { parseSessionRevision, type SessionId } from "@/types/semantic-types.gen";
import type { RemotePresentationIdentity } from "../facade/remotePresentationContract";
import {
  type RuntimeHistoryApplyContext,
  registerRuntimeHistoryApplyOwner,
  requestRuntimeHistoryApply,
  resetRuntimeHistoryApplyOwnerForTests,
} from "./runtimeHistoryApplyOwner";
import type { ReconciliationAckResult } from "./runtimeReconciliationFacade";

const sessionId = buildSessionId("00000000-0000-4000-8000-00000000f001");

const payload = {
  status: "settled" as const,
  session_id: sessionId,
  revision: parseSessionRevision(1),
  settlement_generation: buildSettlementGeneration(1),
  selection: { kind: "empty" as const },
  messages: [],
  workflow_history: [],
};

const identityFor = (id: SessionId): RemotePresentationIdentity => ({
  session: id,
  revision: parseSessionRevision(1),
  settlementGeneration: buildSettlementGeneration(1),
  selection: { kind: "empty" },
});

const contextFor = (id: SessionId): RuntimeHistoryApplyContext => ({
  reconciliationTriggerReason: "route",
  settledIdentity: identityFor(id),
  episodeGeneration: buildReconciliationEpisodeGeneration(1),
});

const acceptedAck = (context: RuntimeHistoryApplyContext): ReconciliationAckResult => ({
  accepted: true,
  disposition: "applied",
  settledIdentity: context.settledIdentity,
  episodeGeneration: context.episodeGeneration,
});

const rejectedAck = (context: RuntimeHistoryApplyContext): ReconciliationAckResult => ({
  accepted: false,
  rejectionReason: "stale",
  settledIdentity: context.settledIdentity,
  episodeGeneration: context.episodeGeneration,
});

describe("runtimeHistoryApplyOwner", () => {
  beforeEach(() => {
    resetRuntimeHistoryApplyOwnerForTests();
  });

  it("returns owner-missing when no owner is registered for the session, never a silent success", () => {
    const context = contextFor(sessionId);
    expect(requestRuntimeHistoryApply(sessionId, payload, context)).toEqual({
      accepted: false,
      rejectionReason: "owner-missing",
      settledIdentity: context.settledIdentity,
      episodeGeneration: context.episodeGeneration,
    });
  });

  it("delegates to the registered owner and forwards its ack result", () => {
    const context = contextFor(sessionId);
    registerRuntimeHistoryApplyOwner(sessionId, (received) =>
      received === payload ? acceptedAck(context) : rejectedAck(context),
    );
    expect(requestRuntimeHistoryApply(sessionId, payload, context)).toEqual(acceptedAck(context));
  });

  it("a later registration for the same session replaces the previous owner", () => {
    const context = contextFor(sessionId);
    registerRuntimeHistoryApplyOwner(sessionId, () => rejectedAck(context));
    registerRuntimeHistoryApplyOwner(sessionId, () => acceptedAck(context));
    expect(requestRuntimeHistoryApply(sessionId, payload, context)).toEqual(acceptedAck(context));
  });

  it("unregistering restores the owner-missing default instead of leaving a stale owner claiming the ack", () => {
    const context = contextFor(sessionId);
    const unregister = registerRuntimeHistoryApplyOwner(sessionId, () => acceptedAck(context));
    unregister();
    expect(requestRuntimeHistoryApply(sessionId, payload, context)).toEqual({
      accepted: false,
      rejectionReason: "owner-missing",
      settledIdentity: context.settledIdentity,
      episodeGeneration: context.episodeGeneration,
    });
  });

  it("unregistering a superseded owner does not remove a later owner registered for the same session", () => {
    const context = contextFor(sessionId);
    const unregisterFirst = registerRuntimeHistoryApplyOwner(sessionId, () => rejectedAck(context));
    registerRuntimeHistoryApplyOwner(sessionId, () => acceptedAck(context));
    unregisterFirst();
    expect(requestRuntimeHistoryApply(sessionId, payload, context)).toEqual(acceptedAck(context));
  });

  it("does not let one session's owner answer for another session", () => {
    const otherSessionId = buildSessionId("00000000-0000-4000-8000-00000000f002");
    const context = contextFor(sessionId);
    const otherContext = contextFor(otherSessionId);
    registerRuntimeHistoryApplyOwner(sessionId, () => acceptedAck(context));
    expect(
      requestRuntimeHistoryApply(otherSessionId, { ...payload, session_id: otherSessionId }, otherContext),
    ).toEqual({
      accepted: false,
      rejectionReason: "owner-missing",
      settledIdentity: otherContext.settledIdentity,
      episodeGeneration: otherContext.episodeGeneration,
    });
  });

  it("rejects a payload whose identity does not exactly match the apply context before invoking the owner", () => {
    const context = contextFor(sessionId);
    const owner = vi.fn(() => acceptedAck(context));
    registerRuntimeHistoryApplyOwner(sessionId, owner);
    const mismatchedContext: RuntimeHistoryApplyContext = {
      ...context,
      settledIdentity: {
        ...context.settledIdentity,
        selection: {
          kind: "selected-leaf",
          message_id: buildMessageId("owner-context-selection"),
        },
      },
    };

    expect(requestRuntimeHistoryApply(sessionId, payload, mismatchedContext)).toEqual({
      accepted: false,
      rejectionReason: "stale",
      settledIdentity: mismatchedContext.settledIdentity,
      episodeGeneration: mismatchedContext.episodeGeneration,
    });
    expect(owner).not.toHaveBeenCalled();
  });
});
