import type { FinishReason } from "@/types/api/contracts.gen";
import type { PartTelemetryOutput, PartTransitionTelemetryOutput } from "@/types/api/types.gen";
import {
  type DurationMilliseconds,
  type MessageId,
  type PartId,
  trustedDurationMilliseconds,
} from "@/types/semantic-types.gen";
import type { StreamingCallbacks, StreamingGenerationData } from "./useChatStreaming";
import type { PauseState } from "./useChatStreaming.control";
import { waitWhilePaused } from "./useChatStreaming.control";
import { processChunkIteration } from "./useChatStreaming.loop.chunk";

export interface ChunkProcessedResult {
  sequence: number;
  contentDelta: string | null;
  reasoningDelta: string | null;
  accumulatedContent: string;
  accumulatedReasoning: string;
  finishReason: FinishReason | null;
}

export interface StreamTelemetryDraft {
  answerPartId: PartId;
  reasoningPartId: PartId | null;
  partTelemetry: Map<PartId, PartTelemetryOutput>;
  transitionTelemetry: StreamPartTransitionTelemetry[];
}

export type StreamPartTransitionTelemetry = Omit<
  PartTransitionTelemetryOutput,
  "duration_ms" | "from_part_id" | "to_part_id"
> & {
  duration_ms?: DurationMilliseconds | null;
  from_part_id?: PartId | null;
  to_part_id?: PartId | null;
};

export class StreamLoopExecutionError extends Error {
  partialContent: string;
  partialReasoning: string;
  hasGeneratedContent: boolean;
  telemetryDraft: StreamTelemetryDraft;
  cause: unknown;

  constructor(
    message: string,
    options: {
      partialContent: string;
      partialReasoning: string;
      hasGeneratedContent: boolean;
      telemetryDraft: StreamTelemetryDraft;
      cause: unknown;
    },
  ) {
    super(message);
    this.name = "StreamLoopExecutionError";
    this.partialContent = options.partialContent;
    this.partialReasoning = options.partialReasoning;
    this.hasGeneratedContent = options.hasGeneratedContent;
    this.telemetryDraft = options.telemetryDraft;
    this.cause = options.cause;
  }
}

export const STREAM_IDLE_TIMEOUT_MS = trustedDurationMilliseconds(45_000);

const createStreamIdleTimeoutError = (): DOMException =>
  new DOMException(`Stream stalled: no data received for ${STREAM_IDLE_TIMEOUT_MS}ms.`, "TimeoutError");

export const isStreamIdleTimeoutError = (error: unknown): boolean =>
  typeof error === "object" && error !== null && "name" in error && error.name === "TimeoutError";

const readNextStreamChunk = async (
  iterator: AsyncIterator<unknown>,
  abortController: AbortController,
): Promise<IteratorResult<unknown>> => {
  return await new Promise<IteratorResult<unknown>>((resolve, reject) => {
    const abortSignal = abortController.signal;
    let timeoutId: ReturnType<typeof globalThis.setTimeout> | null = null;

    const cleanup = () => {
      abortSignal.removeEventListener("abort", handleAbort);
      if (timeoutId !== null) {
        globalThis.clearTimeout(timeoutId);
        timeoutId = null;
      }
    };

    const handleAbort = () => {
      cleanup();
      reject(new DOMException("The user aborted a request.", "AbortError"));
    };

    if (abortSignal.aborted) {
      handleAbort();
      return;
    }

    abortSignal.addEventListener("abort", handleAbort, { once: true });
    // lint: timer-lifecycle-exempt - legacy site, migrate to useTimeoutScheduler in the timer-lifecycle follow-up
    timeoutId = globalThis.setTimeout(() => {
      const timeoutError = createStreamIdleTimeoutError();
      cleanup();
      abortController.abort(timeoutError);
      reject(timeoutError);
    }, STREAM_IDLE_TIMEOUT_MS);

    void iterator
      .next()
      .then((result) => {
        cleanup();
        resolve(result);
      })
      .catch((error) => {
        cleanup();
        reject(error);
      });
  });
};

export const processStreamLoop = async (
  stream: AsyncIterable<unknown>,
  abortController: AbortController,
  callbacks: StreamingCallbacks,
  assistantMessageId: MessageId,
  accumulatedContent: string,
  continuationPrefix: string | null,
  accumulatedReasoning: string,
  accumulatedData: StreamingGenerationData,
  extractErrorMessage: (error: unknown, message: string) => unknown,
  pauseState: PauseState,
  telemetryDraft: StreamTelemetryDraft,
  onChunkProcessed?: (result: ChunkProcessedResult) => Promise<void>,
): Promise<{ content: string; reasoningText: string; wasAborted: boolean }> => {
  let content = accumulatedContent;
  let rawProviderContent = "";
  let rawProviderReasoning = accumulatedReasoning;
  let reasoningText = accumulatedReasoning;
  let wasAborted = false;
  let sequence = 0;
  const iterator = stream[Symbol.asyncIterator]();

  while (true) {
    let chunkResult: IteratorResult<unknown>;
    try {
      chunkResult = await readNextStreamChunk(iterator, abortController);
    } catch (error) {
      throw new StreamLoopExecutionError("stream loop failed", {
        partialContent: content,
        partialReasoning: reasoningText,
        hasGeneratedContent: rawProviderContent.length > 0 || rawProviderReasoning.length > 0,
        telemetryDraft,
        cause: error,
      });
    }

    if (chunkResult.done) break;
    if (abortController.signal.aborted) {
      wasAborted = true;
      break;
    }
    await waitWhilePaused(pauseState, abortController.signal);
    if (abortController.signal.aborted) {
      wasAborted = true;
      break;
    }

    sequence += 1;
    const result = await processChunkIteration(
      chunkResult.value,
      callbacks,
      assistantMessageId,
      accumulatedData,
      content,
      accumulatedContent,
      rawProviderContent,
      rawProviderReasoning,
      continuationPrefix,
      reasoningText,
      extractErrorMessage,
      telemetryDraft,
      sequence,
      onChunkProcessed,
    );
    if (result !== null) {
      content = result.content;
      rawProviderContent = result.rawProviderContent;
      rawProviderReasoning = result.rawProviderReasoning;
      reasoningText = result.reasoningText;
    }
  }

  return { content, reasoningText, wasAborted };
};
