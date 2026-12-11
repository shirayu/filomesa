/**
 * Mock stream utilities for testing chat streaming functionality
 * Provides helpers for creating mock SSE streams and stream chunks
 */

import type { StreamingGenerationData } from "@/features/chat/hooks/useChatStreaming";
import type { StreamChunk } from "@/features/chat/streaming/chatStream";

/**
 * Creates a mock async generator for chat streams
 * Yields chunks with the provided content strings
 */
export const createMockStreamGenerator = (
  chunks: string[],
  options?: {
    generationData?: Partial<StreamingGenerationData>;
    includeMetadataInLast?: boolean;
  },
): AsyncGenerator<StreamChunk> => {
  const { generationData, includeMetadataInLast = true } = options ?? {};

  return (async function* () {
    for (const [index, content] of chunks.entries()) {
      const isLast = index === chunks.length - 1;
      const chunk: StreamChunk = {
        choices: [
          {
            delta: { content },
            finish_reason: isLast ? "stop" : null,
          },
        ],
      };

      if (isLast && includeMetadataInLast && generationData) {
        chunk.model = generationData.generation_request?.model ?? "gpt-3.5-turbo";
        chunk.usage = {
          total_tokens: generationData.generation_result?.token_usage?.total_tokens ?? 10,
          prompt_tokens: generationData.generation_result?.token_usage?.prompt_tokens ?? 5,
          completion_tokens: generationData.generation_result?.token_usage?.completion_tokens ?? 5,
        };
      }

      yield chunk;
    }
  })();
};

/**
 * Creates a single mock stream chunk
 */
export const createMockStreamChunk = (
  content: string,
  options?: {
    finishReason?: "stop" | "length" | "content_filter" | null;
    generationData?: Partial<StreamingGenerationData>;
  },
): StreamChunk => {
  const { finishReason = null, generationData } = options ?? {};

  const chunk: StreamChunk = {
    choices: [
      {
        delta: { content },
        finish_reason: finishReason,
      },
    ],
  };

  if (generationData) {
    chunk.model = generationData.generation_request?.model ?? "gpt-3.5-turbo";
    chunk.usage = {
      total_tokens: generationData.generation_result?.token_usage?.total_tokens ?? 10,
      prompt_tokens: generationData.generation_result?.token_usage?.prompt_tokens ?? 5,
      completion_tokens: generationData.generation_result?.token_usage?.completion_tokens ?? 5,
    };
  }

  return chunk;
};

/**
 * Creates a mock stream that throws an error after yielding some chunks
 */
export const createErrorStreamGenerator = (successfulChunks: string[], error: Error): AsyncGenerator<StreamChunk> => {
  return (async function* () {
    for (const content of successfulChunks) {
      yield {
        choices: [
          {
            delta: { content },
            finish_reason: null,
          },
        ],
      };
    }
    throw error;
  })();
};

/**
 * Creates a mock stream that can be aborted
 * Returns both the generator and an abort function
 */
export const createAbortableStreamGenerator = (
  chunks: string[],
): {
  generator: AsyncGenerator<StreamChunk>;
  abort: () => void;
} => {
  let shouldAbort = false;

  const generator = (async function* () {
    for (const content of chunks) {
      if (shouldAbort) {
        throw new Error("Aborted");
      }

      yield {
        choices: [
          {
            delta: { content },
            finish_reason: null,
          },
        ],
      };

      // Add small delay to simulate network latency
      await new Promise((resolve) => {
        setTimeout(resolve, 10);
      });
    }
  })();

  return {
    generator,
    abort: () => {
      shouldAbort = true;
    },
  };
};

/**
 * Mock process stream chunk result
 */
export interface MockProcessChunkResult {
  content: string | null;
  generation_request?: StreamingGenerationData["generation_request"];
  generation_result?: StreamingGenerationData["generation_result"];
  generation_telemetry?: StreamingGenerationData["generation_telemetry"];
}

/**
 * Creates a sequence of mock process chunk results
 * Used for mocking processStreamChunk function
 */
export const createMockProcessResults = (
  chunks: string[],
  finalGenerationData?: Partial<StreamingGenerationData>,
): MockProcessChunkResult[] => {
  return chunks.map((content, index) => {
    const isLast = index === chunks.length - 1;
    const result: MockProcessChunkResult = { content };

    if (isLast && finalGenerationData) {
      result.generation_request = finalGenerationData.generation_request ?? {
        model: "gpt-3.5-turbo",
      };
      result.generation_result = finalGenerationData.generation_result;
      result.generation_telemetry = finalGenerationData.generation_telemetry;
    }

    return result;
  });
};

/**
 * Helper to create a simple mock for createChatStream
 * Returns a function that can be used with vi.mocked()
 */
export const mockChatStream = (chunks: string[], generationData?: Partial<StreamingGenerationData>) => {
  return () => Promise.resolve(createMockStreamGenerator(chunks, { generationData }));
};

/**
 * Helper to create a mock for processStreamChunk
 * Returns a function that returns results in sequence
 */
export const mockProcessStreamChunk = (results: MockProcessChunkResult[]) => {
  let callCount = 0;
  return () => {
    const result = results[callCount] ?? {};
    callCount += 1;
    return result;
  };
};

/**
 * Creates a stalled stream generator that yields an optional prefix of chunks
 * then hangs indefinitely, simulating an upstream that stops sending data.
 *
 * Use with vi.useFakeTimers() and advance time by STREAM_IDLE_TIMEOUT_MS to
 * trigger the frontend idle timeout without an infinite test hang.
 */
export const createStalledStreamGenerator = (prefixChunks: string[] = ["partial"]): AsyncGenerator<unknown> => {
  const never = new Promise<never>(() => {});
  return (async function* () {
    for (const content of prefixChunks) {
      yield { choices: [{ delta: { content } }] };
    }
    await never;
  })();
};
