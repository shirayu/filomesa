import { describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import { parseSessionRevision } from "@/types/semantic-types.gen";
import type { StreamingCallbacks, StreamingGenerationData } from "./useChatStreaming";
import { applyProcessedChunk } from "./useChatStreaming.loop.chunk";

const validPersistenceEvidence = () => ({
  mutation_id: "send_assistant_message",
  persisted_step_kind: "assistant_message_persist",
  conflict_policy: "retry_noop",
  source: "stream_metadata",
  caller_kind: "chat_stream_send_api",
  session_id: "00000000-0000-4000-8000-000000000001",
  session_revision: 1,
  replayed: false,
});

const callbacks: StreamingCallbacks = {
  onContentUpdate: vi.fn(),
  onReasoningUpdate: vi.fn(),
  onInitializeStreamBuffer: vi.fn(),
  onReasoningPartIdAssigned: vi.fn(),
  onFinish: vi.fn(),
  onError: vi.fn(),
  onRemoveMessage: vi.fn(),
  setIsLoading: vi.fn(),
  setStreamingMessageId: vi.fn(),
  setRegeneratingMessageId: vi.fn(),
  setMessageOperationState: vi.fn(),
};

describe("applyProcessedChunk metadata validation", () => {
  it("does not replace accumulated durable metadata when a stream metadata frame is invalid", () => {
    const persistedMessageId = buildMessageId("persisted-assistant");
    const accumulatedData: StreamingGenerationData = {
      persisted_message: { id: persistedMessageId },
      session_revision: parseSessionRevision(2),
    };

    applyProcessedChunk(
      { type: "metadata", session_revision: 0 },
      callbacks,
      buildMessageId("assistant"),
      accumulatedData,
      "",
      "",
      "",
      "",
      null,
      "",
    );

    expect(accumulatedData).toEqual({
      persisted_message: { id: persistedMessageId },
      session_revision: parseSessionRevision(2),
    });
  });

  it.each([
    ["metadata", { type: "metadata", session_revision: 0 }],
    ["control", { action_id: "not-a-uuid" }],
  ])("does not update streaming state when an invalid %s frame includes choices", (_kind, frame) => {
    const persistedMessageId = buildMessageId("persisted-assistant");
    const accumulatedData: StreamingGenerationData = {
      persisted_message: { id: persistedMessageId },
      session_revision: parseSessionRevision(2),
    };

    const result = applyProcessedChunk(
      { ...frame, choices: [{ delta: { content: "must-not-accept", reasoning_content: "must-not-accept" } }] },
      callbacks,
      buildMessageId("assistant"),
      accumulatedData,
      "existing content",
      "",
      "existing content",
      "existing reasoning",
      null,
      "existing reasoning",
    );

    expect(result).toMatchObject({
      content: "existing content",
      rawProviderContent: "existing content",
      rawProviderReasoning: "existing reasoning",
      reasoningText: "existing reasoning",
    });
    expect(accumulatedData).toEqual({
      persisted_message: { id: persistedMessageId },
      session_revision: parseSessionRevision(2),
    });
    expect(callbacks.onContentUpdate).not.toHaveBeenCalled();
    expect(callbacks.onReasoningUpdate).not.toHaveBeenCalled();
  });

  it.each([
    ["persisted message", { persisted_message: { id: "00000000-0000-4000-8000-000000000002", unexpected: true } }],
    ["persistence evidence", { persistence_evidence: { ...validPersistenceEvidence(), unexpected: true } }],
    [
      "evidence by step",
      {
        evidence_by_step: {
          assistant_message_persist: { ...validPersistenceEvidence(), unexpected: true },
        },
      },
    ],
  ])("does not update streaming state when an invalid nested %s is received", (_route, metadata) => {
    const persistedMessageId = buildMessageId("persisted-assistant");
    const accumulatedData: StreamingGenerationData = {
      persisted_message: { id: persistedMessageId },
      session_revision: parseSessionRevision(2),
    };

    const result = applyProcessedChunk(
      {
        type: "metadata",
        ...metadata,
      },
      callbacks,
      buildMessageId("assistant"),
      accumulatedData,
      "existing content",
      "",
      "existing content",
      "existing reasoning",
      null,
      "existing reasoning",
    );

    expect(result).toMatchObject({
      content: "existing content",
      rawProviderContent: "existing content",
      rawProviderReasoning: "existing reasoning",
      reasoningText: "existing reasoning",
    });
    expect(accumulatedData).toEqual({
      persisted_message: { id: persistedMessageId },
      session_revision: parseSessionRevision(2),
    });
    expect(callbacks.onContentUpdate).not.toHaveBeenCalled();
    expect(callbacks.onReasoningUpdate).not.toHaveBeenCalled();
  });
});
