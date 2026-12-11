import { beforeEach, describe, expect, it, vi } from "vitest";
import { processStreamChunk } from "@/features/chat/streaming/chatStream";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { StreamingCallbacks, StreamingGenerationData } from "./useChatStreaming";
import { applyProcessedChunk } from "./useChatStreaming.loop.chunk";

vi.mock("@/features/chat/streaming/chatStream", () => ({
  processStreamChunk: vi.fn(),
}));

describe("applyProcessedChunk", () => {
  let callbacks: StreamingCallbacks;

  beforeEach(() => {
    vi.clearAllMocks();
    callbacks = {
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
  });

  it("keeps raw contentDelta while folding continuation prefix overlap", () => {
    const accumulatedData: StreamingGenerationData = {};
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: "that i am ",
      reasoningContent: "plan",
    });

    const result = applyProcessedChunk(
      {},
      callbacks,
      buildMessageId("assistant-1"),
      accumulatedData,
      "that i",
      "that i",
      "",
      "",
      "that i",
      "",
    );

    expect(callbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-1"), "that i am ");
    expect(callbacks.onReasoningUpdate).toHaveBeenCalledWith(buildMessageId("assistant-1"), "plan");
    expect(result.rawProviderContent).toBe("that i am ");
    expect(result.rawProviderReasoning).toBe("plan");
    expect(result.content).toBe("that i am ");
    expect(result.reasoningText).toBe("plan");
    expect(result.chunkResult.contentDelta).toBe("that i am ");
    expect(result.chunkResult.accumulatedContent).toBe("that i am ");
    expect(result.chunkResult.accumulatedReasoning).toBe("plan");
  });

  it("normalizes prefix repeat across chunk boundaries", () => {
    const accumulatedData: StreamingGenerationData = {};
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: "that i am ",
      reasoningContent: null,
    });

    const result = applyProcessedChunk(
      {},
      callbacks,
      buildMessageId("assistant-1"),
      accumulatedData,
      "that i",
      "that i",
      "",
      "",
      "that i",
      "",
    );

    expect(result.rawProviderContent).toBe("that i am ");
    expect(result.content).toBe("that i am ");
    expect(result.chunkResult.contentDelta).toBe("that i am ");
  });

  it("stores normalized reasoning separately on non-continuation streams", () => {
    const accumulatedData: StreamingGenerationData = {};
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: "Hello",
      reasoningContent: "plan",
    });

    const result = applyProcessedChunk(
      {},
      callbacks,
      buildMessageId("assistant-1"),
      accumulatedData,
      "",
      "",
      "",
      "",
      null,
      "",
    );

    expect(callbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-1"), "Hello");
    expect(callbacks.onReasoningUpdate).toHaveBeenCalledWith(buildMessageId("assistant-1"), "plan");
    expect(result.chunkResult.contentDelta).toBe("Hello");
    expect(result.chunkResult.accumulatedContent).toBe("Hello");
    expect(result.chunkResult.accumulatedReasoning).toBe("plan");
  });

  it("stores combined normalized reasoning separately from content", () => {
    const accumulatedData: StreamingGenerationData = {};
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: "Hello",
      reasoningContent: "explicit-plancontent-plan",
    });

    const result = applyProcessedChunk(
      {},
      callbacks,
      buildMessageId("assistant-1"),
      accumulatedData,
      "",
      "",
      "",
      "",
      null,
      "",
    );

    expect(callbacks.onReasoningUpdate).toHaveBeenCalledWith(
      buildMessageId("assistant-1"),
      "explicit-plancontent-plan",
    );
    expect(result.rawProviderReasoning).toBe("explicit-plancontent-plan");
    expect(result.reasoningText).toBe("explicit-plancontent-plan");
  });

  it("publishes model-loading progress and clears it when provider output starts", () => {
    const accumulatedData: StreamingGenerationData = {};
    const onModelLoading = vi.fn();
    callbacks.onModelLoading = onModelLoading;
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({
        content: null,
        reasoningContent: null,
        modelLoading: { type: "model_loading", message: "Queue position: #2", queue_position: 2 },
      })
      .mockReturnValueOnce({ content: "ready", reasoningContent: null });

    const first = applyProcessedChunk(
      {},
      callbacks,
      buildMessageId("assistant-loading"),
      accumulatedData,
      "",
      "",
      "",
      "",
      null,
      "",
    );
    applyProcessedChunk(
      {},
      callbacks,
      buildMessageId("assistant-loading"),
      accumulatedData,
      first.content,
      "",
      first.rawProviderContent,
      first.rawProviderReasoning,
      null,
      first.reasoningText,
    );

    expect(onModelLoading).toHaveBeenNthCalledWith(1, {
      type: "model_loading",
      message: "Queue position: #2",
      queue_position: 2,
    });
    expect(onModelLoading).toHaveBeenLastCalledWith(null);
  });
});
