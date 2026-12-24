import { StreamingError } from "@/features/chat/streaming/chatStream.errors";
import { buildErrorId } from "@/test/utils/semantic-type-builders";
import { EXTERNAL_API_ERROR_CODE } from "@/types/api/contracts.gen";

/** Provider error frame as the SSE parser raises it. */
export const createProviderStreamingError = (overrides: Record<string, unknown> = {}): StreamingError =>
  new StreamingError({
    detail: "Provider failed",
    error_id: buildErrorId("provider-failure"),
    error_code: EXTERNAL_API_ERROR_CODE.OPENAI_STREAM_INTERRUPTED,
    category: "chat",
    workflow_error_policy: null,
    ...overrides,
  });
