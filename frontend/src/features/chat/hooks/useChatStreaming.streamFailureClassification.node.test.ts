import { describe, expect, it } from "vitest";
import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import { StreamingProtocolError } from "../streaming/chatStream.errors";
import { classifyStreamFailure } from "./useChatStreaming.streamFailureClassification";

describe("classifyStreamFailure", () => {
  it("builds a terminal action matrix for stream failures", () => {
    expect(
      classifyStreamFailure({
        streamError: new Error("network"),
        persistedFailure: false,
        isOnlyRecord: false,
        wasAborted: false,
        abortPolicy: "commit-partial",
        partialContent: "partial",
        partialReasoning: "",
      }),
    ).toMatchObject({
      kind: "provider-or-transport-failure",
      streamStatus: "error",
      terminalAction: {
        assistantAction: "finalize-partial",
        shouldNotifyError: true,
        shouldBuildWorkflowMessage: true,
      },
      localActionFailureDisposition: "retain-until-history-apply",
      shouldRecoverSessionRevision: false,
    });

    expect(
      classifyStreamFailure({
        streamError: new Error("network"),
        persistedFailure: false,
        isOnlyRecord: false,
        wasAborted: false,
        abortPolicy: "commit-partial",
        partialContent: "",
        partialReasoning: "",
      }).terminalAction.assistantAction,
    ).toBe("remove");

    expect(
      classifyStreamFailure({
        streamError: new StreamingProtocolError(new Error("malformed SSE")),
        persistedFailure: false,
        isOnlyRecord: false,
        wasAborted: false,
        abortPolicy: "commit-partial",
        partialContent: "partial",
        partialReasoning: "",
      }).terminalAction.assistantAction,
    ).toBe("remove");

    expect(
      classifyStreamFailure({
        streamError: { error_code: CHAT_ERROR_CODE.SESSION_REVISION_CONFLICT },
        persistedFailure: false,
        isOnlyRecord: false,
        wasAborted: false,
        abortPolicy: "commit-partial",
        partialContent: "",
        partialReasoning: "",
      }),
    ).toMatchObject({
      kind: "pre-start-persistence-failure",
      streamStatus: "error",
      terminalAction: {
        assistantAction: "remove",
        shouldNotifyError: true,
        shouldBuildWorkflowMessage: false,
      },
      localActionFailureDisposition: "none",
      shouldRecoverSessionRevision: false,
    });

    expect(
      classifyStreamFailure({
        streamError: { error_code: CHAT_ERROR_CODE.SESSION_REVISION_CONFLICT },
        persistedFailure: false,
        isOnlyRecord: false,
        wasAborted: false,
        abortPolicy: "commit-partial",
        partialContent: "partial",
        partialReasoning: "",
      }),
    ).toMatchObject({
      kind: "persistence-conflict-after-content",
      streamStatus: "error",
      terminalAction: {
        assistantAction: "finalize-partial",
        shouldNotifyError: true,
        shouldBuildWorkflowMessage: true,
      },
      localActionFailureDisposition: "retain-until-history-apply",
      shouldRecoverSessionRevision: false,
    });

    expect(
      classifyStreamFailure({
        streamError: new Error("aborted"),
        persistedFailure: false,
        isOnlyRecord: false,
        wasAborted: true,
        abortPolicy: "commit-partial",
        partialContent: "partial",
        partialReasoning: "",
      }),
    ).toMatchObject({
      kind: "commit-partial-abort",
      streamStatus: "aborted",
      terminalAction: {
        assistantAction: "finalize-aborted-partial",
        shouldNotifyError: false,
        shouldBuildWorkflowMessage: true,
      },
      localActionFailureDisposition: "retain-until-history-apply",
      shouldRecoverSessionRevision: true,
    });

    expect(
      classifyStreamFailure({
        streamError: new Error("discarded"),
        persistedFailure: false,
        isOnlyRecord: false,
        wasAborted: true,
        abortPolicy: "discard-partial",
        partialContent: "partial",
        partialReasoning: "",
      }),
    ).toMatchObject({
      kind: "discard-partial-abort",
      streamStatus: "aborted",
      terminalAction: {
        assistantAction: "remove",
        shouldNotifyError: false,
        shouldBuildWorkflowMessage: false,
      },
      localActionFailureDisposition: "clear-definitive-failure",
      shouldRecoverSessionRevision: false,
    });
  });

  it.each([
    { output: "with output", partialContent: "partial", wasAborted: false, workflowMessage: true },
    { output: "without output", partialContent: "", wasAborted: false, workflowMessage: false },
    { output: "when Stop lands after the save", partialContent: "", wasAborted: true, workflowMessage: false },
  ])("adopts the failed answer the backend saved $output", ({ partialContent, wasAborted, workflowMessage }) => {
    expect(
      classifyStreamFailure({
        streamError: new Error("provider failed"),
        persistedFailure: true,
        isOnlyRecord: false,
        wasAborted,
        abortPolicy: "commit-partial",
        partialContent,
        partialReasoning: "",
      }),
    ).toEqual({
      kind: "persisted-failure",
      streamStatus: "error",
      terminalAction: {
        assistantAction: "adopt-persisted",
        shouldNotifyError: true,
        shouldBuildWorkflowMessage: workflowMessage,
      },
      localActionFailureDisposition: "retain-until-history-apply",
      shouldRecoverSessionRevision: false,
    });
  });

  it("discards the local answer on a discard-partial departure even when the failure was saved", () => {
    expect(
      classifyStreamFailure({
        streamError: new Error("aborted"),
        persistedFailure: true,
        isOnlyRecord: false,
        wasAborted: true,
        abortPolicy: "discard-partial",
        partialContent: "partial",
        partialReasoning: "",
      }).kind,
    ).toBe("discard-partial-abort");
  });

  it.each([
    { failure: "an ordinary error", streamError: new Error("network"), action: "finalize-partial" },
    { failure: "a malformed frame", streamError: new StreamingProtocolError(new Error("bad")), action: "remove" },
  ])("handles $failure without output when the page holds the only record", ({ streamError, action }) => {
    expect(
      classifyStreamFailure({
        streamError,
        persistedFailure: false,
        isOnlyRecord: true,
        wasAborted: false,
        abortPolicy: "commit-partial",
        partialContent: "",
        partialReasoning: "",
      }).terminalAction,
    ).toEqual({ assistantAction: action, shouldNotifyError: true, shouldBuildWorkflowMessage: false });
  });
});
