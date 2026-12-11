import { describe, expect, it } from "vitest";
import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import { StreamingProtocolError } from "../streaming/chatStream.errors";
import { classifyStreamFailure } from "./useChatStreaming.streamFailureClassification";

describe("classifyStreamFailure", () => {
  it("builds a terminal action matrix for stream failures", () => {
    expect(
      classifyStreamFailure({
        streamError: new Error("network"),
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
        wasAborted: false,
        abortPolicy: "commit-partial",
        partialContent: "",
        partialReasoning: "",
      }).terminalAction.assistantAction,
    ).toBe("remove");

    expect(
      classifyStreamFailure({
        streamError: new StreamingProtocolError(new Error("malformed SSE")),
        wasAborted: false,
        abortPolicy: "commit-partial",
        partialContent: "partial",
        partialReasoning: "",
      }).terminalAction.assistantAction,
    ).toBe("remove");

    expect(
      classifyStreamFailure({
        streamError: { error_code: CHAT_ERROR_CODE.SESSION_REVISION_CONFLICT },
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
});
