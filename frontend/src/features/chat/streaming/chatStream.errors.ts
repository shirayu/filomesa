import { zErrorResponse, zStreamingErrorType } from "@/types/api/zod.gen";
import { BackendResponseError } from "@/types/errors";

const zStreamingErrorDetail = zErrorResponse.extend({
  type: zStreamingErrorType,
});

export class StreamingError extends BackendResponseError {
  constructor(response: unknown) {
    super(response);
    this.name = "StreamingError";
  }
}

export class StreamingProtocolError extends Error {
  readonly cause: unknown;

  constructor(cause: unknown) {
    super("Streaming response contained malformed data.");
    this.name = "StreamingProtocolError";
    this.cause = cause;
  }
}

export const extractStreamingError = (parsed: unknown): StreamingError | null => {
  if (!(parsed && typeof parsed === "object" && "error" in parsed)) {
    return null;
  }

  const error = (parsed as Record<string, unknown>).error;
  if (!(error && typeof error === "object")) {
    throw new StreamingProtocolError(new Error("SSE error field must be an object"));
  }

  const result = zStreamingErrorDetail.safeParse(error);
  if (!result.success) {
    throw new StreamingProtocolError(result.error);
  }

  return new StreamingError(result.data);
};
