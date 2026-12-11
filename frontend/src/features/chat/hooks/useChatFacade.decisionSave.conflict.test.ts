import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  buildDecisionPairMessages,
  type DecisionExecutionSnapshot,
  type DecisionPairMessages,
} from "@/features/chat/decision/decisionPairSave";
import {
  commitAcceptedApplyRevision,
  resetChatSaveCoordinatorForTest,
  seedSessionRevisionForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import {
  buildMessageId,
  buildSessionId,
  buildSessionRevision,
  buildTokenCount,
} from "@/test/utils/semantic-type-builders";
import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import type { DecisionInputPart, DecisionOutputPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { useChatFacadeDecisionSave } from "./useChatFacade.decisionSave";

const putMessages = vi.hoisted(() => vi.fn());
vi.mock("@/types/api/sdk.gen", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/types/api/sdk.gen")>()),
  updateChatSessionMessagesApiSessionsSessionIdPut: putMessages,
}));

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
const snapshot: DecisionExecutionSnapshot = {
  boundaryKey: createSessionChatBoundaryKey(sessionId),
  sessionId,
  isTempMode: false,
  branchMessages: [parent],
  parentMessageId: parentId,
  userMessageId: buildMessageId("decision-user"),
  assistantMessageId: buildMessageId("decision-assistant"),
  createdAt: "2026-02-20T00:01:00Z",
  assistantCreatedAt: "2026-02-20T00:01:00Z",
};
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

const accepted = (pair: DecisionPairMessages, revision: number) => ({
  data: {
    session: { id: sessionId, revision: buildSessionRevision(revision) },
    saved_messages: [pair.user, pair.assistant].map((message) => ({ ...message, session_id: sessionId })),
  },
});

describe("Decision pair save under revision conflict", () => {
  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
    putMessages.mockReset();
    seedSessionRevisionForTest(sessionId, 3);
  });

  it("yields exactly one identical pair on the captured parent after conflict recovery", async () => {
    const pair = buildDecisionPairMessages({ snapshot, input, output, imageParts: [] });
    putMessages
      .mockRejectedValueOnce({ error_code: CHAT_ERROR_CODE.SESSION_REVISION_CONFLICT })
      .mockResolvedValueOnce(accepted(pair, 5));
    const addMessage = vi.fn();
    const { result } = renderHook(() =>
      useChatFacadeDecisionSave({
        isTempMode: false,
        currentSessionId: sessionId,
        addMessage,
        applyCanonicalMessage: vi.fn(),
      }),
    );
    const save = result.current;

    const conflicted = await save(snapshot, pair, { insertLocally: true });
    const whileClosed = await save(snapshot, pair, { insertLocally: false });

    expect(conflicted.status).toBe("failed");
    expect(whileClosed).toEqual({ status: "blocked", reason: "mutation-gate" });
    expect(putMessages).toHaveBeenCalledTimes(1);

    commitAcceptedApplyRevision(sessionId, buildSessionRevision(4));
    const recovered = await save(snapshot, pair, { insertLocally: false });

    expect(recovered).toEqual({ status: "saved" });
    expect(putMessages).toHaveBeenCalledTimes(2);
    const [first, second] = putMessages.mock.calls.map(([options]) => options.body);
    expect(first.expected_revision).toBe(3);
    expect(second.expected_revision).toBe(4);
    expect(second.messages).toEqual(first.messages);
    expect(second.messages.map((message: { id: string }) => message.id)).toEqual([
      parentId,
      pair.user.id,
      pair.assistant.id,
    ]);
    expect(second.messages[1].parent_chat_message_id).toBe(parentId);
    expect(addMessage).toHaveBeenCalledTimes(2);
  });
});
