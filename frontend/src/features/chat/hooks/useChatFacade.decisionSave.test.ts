import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  buildDecisionPairMessages,
  type DecisionExecutionSnapshot,
  type DecisionPairMessages,
} from "@/features/chat/decision/decisionPairSave";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { buildMessageId, buildSessionId, buildTokenCount } from "@/test/utils/semantic-type-builders";
import type { DecisionInputPart, DecisionOutputPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { useChatFacadeDecisionSave } from "./useChatFacade.decisionSave";

const saveSession = vi.hoisted(() => vi.fn());
vi.mock("@/features/chat/sessions/chatSessionService", () => ({ chatSessionService: { saveSession } }));

const sessionId = buildSessionId("session-a");
const parentId = buildMessageId("parent");
const model = trustedWireModelId("llama/decider");

const parent: Message = {
  id: parentId,
  role: "user",
  parts: [{ type: "text", text: "hello" }],
  session_id: sessionId,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2026-02-20T00:00:00Z",
};

const snapshot = (overrides: Partial<DecisionExecutionSnapshot> = {}): DecisionExecutionSnapshot => ({
  boundaryKey: createSessionChatBoundaryKey(sessionId),
  sessionId,
  isTempMode: false,
  branchMessages: [parent],
  parentMessageId: parentId,
  userMessageId: buildMessageId("decision-user"),
  assistantMessageId: buildMessageId("decision-assistant"),
  createdAt: "2026-02-20T00:01:00Z",
  assistantCreatedAt: "2026-02-20T00:01:00Z",
  ...overrides,
});

const input: DecisionInputPart = {
  type: "decision_input",
  model,
  state: "s",
  questions: { q1: { type: "noul", instructions: "Is it?" } },
};
const output: DecisionOutputPart = {
  type: "decision_output",
  model,
  answers: { q1: { type: "noul", noul: 0.5 } },
  usage: { input_tokens: buildTokenCount(1), output_tokens: buildTokenCount(0) },
};

const savedResponse = (pair: DecisionPairMessages) => ({
  session: { id: sessionId, revision: 5 },
  saved_messages: [pair.user, pair.assistant].map((message) => ({ ...message, session_id: sessionId })),
});

const setup = ({
  currentSessionId = sessionId,
  isTempMode = false,
}: {
  currentSessionId?: typeof sessionId | null;
  isTempMode?: boolean;
} = {}) => {
  const addMessage = vi.fn();
  const applyCanonicalMessage = vi.fn();
  const onSessionSaved = vi.fn();
  const { result } = renderHook(() =>
    useChatFacadeDecisionSave({
      isTempMode,
      currentSessionId: currentSessionId ?? undefined,
      addMessage,
      applyCanonicalMessage,
      onSessionSaved,
    }),
  );
  return { save: result.current, addMessage, applyCanonicalMessage, onSessionSaved };
};

describe("useChatFacadeDecisionSave", () => {
  beforeEach(() => saveSession.mockReset());

  it("saves the branch plus the pair in one request and adopts the canonical messages by stable ID", async () => {
    const snap = snapshot();
    const pair = buildDecisionPairMessages({ snapshot: snap, input, output, imageParts: [] });
    saveSession.mockResolvedValue(savedResponse(pair));
    const { save, addMessage, applyCanonicalMessage, onSessionSaved } = setup();

    const result = await save(snap, pair, { insertLocally: true });

    expect(result).toEqual({ status: "saved" });
    expect(saveSession).toHaveBeenCalledTimes(1);
    expect(saveSession).toHaveBeenCalledWith([parent, pair.user, pair.assistant], sessionId);
    expect(addMessage).toHaveBeenNthCalledWith(1, pair.user);
    expect(addMessage).toHaveBeenNthCalledWith(2, pair.assistant);
    expect(applyCanonicalMessage).toHaveBeenCalledWith(pair.user.id, expect.objectContaining({ id: pair.user.id }));
    expect(applyCanonicalMessage).toHaveBeenCalledWith(
      pair.assistant.id,
      expect.objectContaining({ id: pair.assistant.id }),
    );
    expect(onSessionSaved).toHaveBeenCalledTimes(1);
  });

  it("retries after a lost response with the identical payload and never inserts the pair twice", async () => {
    const snap = snapshot();
    const pair = buildDecisionPairMessages({ snapshot: snap, input, output, imageParts: [] });
    saveSession.mockRejectedValueOnce(new Error("response lost")).mockResolvedValueOnce(savedResponse(pair));
    const { save, addMessage } = setup();

    const first = await save(snap, pair, { insertLocally: true });
    const second = await save(snap, pair, { insertLocally: false });

    expect(first.status).toBe("failed");
    expect(second).toEqual({ status: "saved" });
    expect(saveSession).toHaveBeenCalledTimes(2);
    expect(saveSession.mock.calls[1]).toEqual(saveSession.mock.calls[0]);
    expect(addMessage).toHaveBeenCalledTimes(2);
  });

  it("treats a response that does not contain exactly the pair as a failure", async () => {
    const snap = snapshot();
    const pair = buildDecisionPairMessages({ snapshot: snap, input, output, imageParts: [] });
    const partial = savedResponse(pair);
    saveSession.mockResolvedValue({ ...partial, saved_messages: partial.saved_messages.slice(0, 1) });
    const { save, applyCanonicalMessage } = setup();

    const result = await save(snap, pair, { insertLocally: true });

    expect(result.status).toBe("failed");
    expect(applyCanonicalMessage).not.toHaveBeenCalled();
  });

  it("refuses to save into a session other than the one that initiated the decision", async () => {
    const snap = snapshot();
    const pair = buildDecisionPairMessages({ snapshot: snap, input, output, imageParts: [] });
    const { save, addMessage } = setup({ currentSessionId: buildSessionId("session-b") });

    const result = await save(snap, pair, { insertLocally: true });

    expect(result).toEqual({ status: "blocked", reason: "boundary-changed" });
    expect(saveSession).not.toHaveBeenCalled();
    expect(addMessage).not.toHaveBeenCalled();
  });

  it("keeps a temporary chat pair local without calling the save API", async () => {
    const snap = snapshot({ sessionId: undefined, isTempMode: true, branchMessages: [], parentMessageId: null });
    const pair = buildDecisionPairMessages({ snapshot: snap, input, output, imageParts: [] });
    const { save, addMessage } = setup({ currentSessionId: null, isTempMode: true });

    const result = await save({ ...snap, boundaryKey: CHAT_BOUNDARY_KEYS.temp }, pair, { insertLocally: true });

    expect(result).toEqual({ status: "saved" });
    expect(saveSession).not.toHaveBeenCalled();
    expect(addMessage).toHaveBeenCalledTimes(2);
  });
});
