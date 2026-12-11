import { describe, expect, it, vi } from "vitest";
import { createMutationResponsePersistenceEvidence } from "@/features/chat/persistence/evidence";
import { publishChatSessionChanged } from "@/features/chat/sessions/chatSessionEvents";
import { CHAT_SESSION_CHANGED_MUTATION } from "@/services/crossTabEvents";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { PERSISTED_MUTATION_STEP_KIND, type PersistedMutationStepKind } from "@/types/api/contracts.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import {
  applyPersistedActionOutcomeToSaveStatus,
  classifyPersistedActionSaveStatus,
} from "./persistedActionSaveStatus";

vi.mock("@/features/chat/sessions/chatSessionEvents", () => ({
  publishChatSessionChanged: vi.fn(),
}));

const USER_STEP = PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST;
const ASSISTANT_STEP = PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST;
const CONTINUATION_STEP = PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST;
const EDIT_STEP = PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE;

const classify = (outcome: Parameters<typeof classifyPersistedActionSaveStatus>[0]["outcome"]) =>
  classifyPersistedActionSaveStatus({
    isTempMode: false,
    currentSessionId: buildSessionId("session-1"),
    outcome,
  });

const evidence = (
  step: PersistedMutationStepKind,
  overrides: Partial<Parameters<typeof createMutationResponsePersistenceEvidence>[0]> = {},
) =>
  createMutationResponsePersistenceEvidence({
    sessionId: buildSessionId("session-1"),
    revision: trustedSessionRevision(1),
    step,
    messageId: buildMessageId(`${step}-message`),
    ...overrides,
  });

describe("classifyPersistedActionSaveStatus", () => {
  it("requires evidence keyed by every required step", () => {
    expect(
      classify({
        status: "saved",
        actionKind: "edit-save-and-submit",
        evidenceByStep: { [EDIT_STEP]: evidence(EDIT_STEP) },
      }),
    ).toBe("unsaved");
  });

  it("rejects current-session evidence when it belongs to the wrong step", () => {
    expect(
      classify({
        status: "saved",
        actionKind: "edit-save",
        evidenceByStep: { [EDIT_STEP]: evidence(ASSISTANT_STEP) },
      }),
    ).toBe("unsaved");
  });

  it("rejects empty evidence maps for the action-required steps", () => {
    expect(classify({ status: "saved", actionKind: "edit-save", evidenceByStep: {} })).toBe("unsaved");
  });

  it("requires send-message evidence for both the user message and assistant stream", () => {
    expect(
      classify({
        status: "saved",
        actionKind: "send-message",
        evidenceByStep: { [ASSISTANT_STEP]: evidence(ASSISTANT_STEP) },
      }),
    ).toBe("unsaved");
  });

  it("does not accept canonical revision baton evidence as saved proof", () => {
    expect(
      classify({
        status: "saved",
        actionKind: "send-message",
        evidenceByStep: {
          [USER_STEP]: {
            kind: "canonical-revision-baton",
            sessionId: buildSessionId("session-1"),
            revision: trustedSessionRevision(1),
            step: USER_STEP,
            messageId: buildMessageId("user-message-message"),
          },
          [ASSISTANT_STEP]: evidence(ASSISTANT_STEP),
        },
      }),
    ).toBe("unsaved");
  });

  it("rejects evidence from another session even when required steps are present", () => {
    expect(
      classify({
        status: "saved",
        actionKind: "send-message",
        evidenceByStep: {
          [USER_STEP]: evidence(USER_STEP, { sessionId: buildSessionId("session-2") }),
          [ASSISTANT_STEP]: evidence(ASSISTANT_STEP),
        },
      }),
    ).toBe("unsaved");
  });

  it("checks expected target message ids when provided", () => {
    expect(
      classify({
        status: "saved",
        actionKind: "edit-save",
        evidenceByStep: { [EDIT_STEP]: evidence(EDIT_STEP, { messageId: buildMessageId("other-message") }) },
        expectedMessageIdByStep: { [EDIT_STEP]: buildMessageId("message_save-message") },
      }),
    ).toBe("unsaved");
  });

  it("requires expected target message ids for target-bearing saved steps", () => {
    expect(
      classify({
        status: "saved",
        actionKind: "edit-save",
        evidenceByStep: { [EDIT_STEP]: evidence(EDIT_STEP) },
      }),
    ).toBe("unsaved");
  });

  it("checks expected deleted source ids when provided", () => {
    expect(
      classify({
        status: "saved",
        actionKind: "continue-assistant",
        evidenceByStep: {
          [CONTINUATION_STEP]: evidence(CONTINUATION_STEP, { deletedSourceMessageId: buildMessageId("other-source") }),
        },
        expectedDeletedSourceMessageIdByStep: { [CONTINUATION_STEP]: buildMessageId("source-1") },
      }),
    ).toBe("unsaved");
  });

  it("returns saved only when required evidence covers the current session and targets", () => {
    expect(
      classify({
        status: "saved",
        actionKind: "edit-save-and-submit",
        evidenceByStep: {
          [EDIT_STEP]: evidence(EDIT_STEP),
          [ASSISTANT_STEP]: evidence(ASSISTANT_STEP, { deletedSourceMessageId: buildMessageId("source-1") }),
        },
        expectedMessageIdByStep: {
          [EDIT_STEP]: buildMessageId("message_save-message"),
          [ASSISTANT_STEP]: buildMessageId("assistant_message_persist-message"),
        },
        expectedDeletedSourceMessageIdByStep: { [ASSISTANT_STEP]: buildMessageId("source-1") },
      }),
    ).toBe("saved");
  });

  it("uses the save response session identity when the current session is not promoted yet", () => {
    const sessionId = buildSessionId("session-created");
    const messageId = buildMessageId("saved-note");
    expect(
      classifyPersistedActionSaveStatus({
        outcome: {
          status: "saved",
          actionKind: "save-only-message",
          sessionId,
          evidenceByStep: {
            [EDIT_STEP]: evidence(EDIT_STEP, { sessionId, messageId }),
          },
          expectedMessageIdByStep: { [EDIT_STEP]: messageId },
        },
        isTempMode: false,
        currentSessionId: undefined,
      }),
    ).toBe("saved");
  });
});

describe("applyPersistedActionOutcomeToSaveStatus", () => {
  const createSaveStatusController = () => ({ markSaved: vi.fn(), markUnsaved: vi.fn() });

  it("publishes a cross-tab session-changed hint when a stream-backed action becomes saved", () => {
    vi.mocked(publishChatSessionChanged).mockClear();
    const saveStatusController = createSaveStatusController();

    applyPersistedActionOutcomeToSaveStatus({
      outcome: {
        status: "saved",
        actionKind: "send-message",
        evidenceByStep: {
          [USER_STEP]: evidence(USER_STEP),
          [ASSISTANT_STEP]: evidence(ASSISTANT_STEP),
        },
        expectedMessageIdByStep: {
          [USER_STEP]: buildMessageId("user_message_persist-message"),
          [ASSISTANT_STEP]: buildMessageId("assistant_message_persist-message"),
        },
      },
      isTempMode: false,
      currentSessionId: buildSessionId("session-1"),
      saveStatusController,
    });

    expect(saveStatusController.markSaved).toHaveBeenCalledOnce();
    expect(publishChatSessionChanged).toHaveBeenCalledExactlyOnceWith(
      buildSessionId("session-1"),
      CHAT_SESSION_CHANGED_MUTATION.SAVED,
    );
  });

  it("does not publish a cross-tab hint when the outcome is not saved", () => {
    vi.mocked(publishChatSessionChanged).mockClear();
    const saveStatusController = createSaveStatusController();

    applyPersistedActionOutcomeToSaveStatus({
      outcome: { status: "failed", failedStep: ASSISTANT_STEP },
      isTempMode: false,
      currentSessionId: buildSessionId("session-1"),
      saveStatusController,
    });

    expect(saveStatusController.markUnsaved).toHaveBeenCalledOnce();
    expect(publishChatSessionChanged).not.toHaveBeenCalled();
  });

  it("does not publish a cross-tab hint for temp-mode sessions", () => {
    vi.mocked(publishChatSessionChanged).mockClear();
    const saveStatusController = createSaveStatusController();

    applyPersistedActionOutcomeToSaveStatus({
      outcome: {
        status: "saved",
        actionKind: "send-message",
        evidenceByStep: {
          [USER_STEP]: evidence(USER_STEP),
          [ASSISTANT_STEP]: evidence(ASSISTANT_STEP),
        },
        expectedMessageIdByStep: {
          [USER_STEP]: buildMessageId("user_message_persist-message"),
          [ASSISTANT_STEP]: buildMessageId("assistant_message_persist-message"),
        },
      },
      isTempMode: true,
      currentSessionId: buildSessionId("session-1"),
      saveStatusController,
    });

    expect(saveStatusController.markSaved).not.toHaveBeenCalled();
    expect(publishChatSessionChanged).not.toHaveBeenCalled();
  });

  it("routes a notify-required noop to onNotifyRequired instead of the save status controller", () => {
    vi.mocked(publishChatSessionChanged).mockClear();
    const saveStatusController = createSaveStatusController();
    const onNotifyRequired = vi.fn();

    applyPersistedActionOutcomeToSaveStatus({
      outcome: { status: "noop", notify: true, reason: "busy" },
      isTempMode: false,
      currentSessionId: buildSessionId("session-1"),
      saveStatusController,
      onNotifyRequired,
    });

    expect(onNotifyRequired).toHaveBeenCalledExactlyOnceWith("busy");
    expect(saveStatusController.markSaved).not.toHaveBeenCalled();
    expect(saveStatusController.markUnsaved).not.toHaveBeenCalled();
    expect(publishChatSessionChanged).not.toHaveBeenCalled();
  });

  it("does not call onNotifyRequired for a non-notifying background noop", () => {
    const saveStatusController = createSaveStatusController();
    const onNotifyRequired = vi.fn();

    applyPersistedActionOutcomeToSaveStatus({
      outcome: { status: "noop", notify: false },
      isTempMode: false,
      currentSessionId: buildSessionId("session-1"),
      saveStatusController,
      onNotifyRequired,
    });

    expect(onNotifyRequired).not.toHaveBeenCalled();
    expect(saveStatusController.markSaved).not.toHaveBeenCalled();
    expect(saveStatusController.markUnsaved).not.toHaveBeenCalled();
  });
});
