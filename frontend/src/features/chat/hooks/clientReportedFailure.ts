import { GENERATION_FAILURE_SOURCE, STREAM_FAILURE_PHASE } from "@/types/api/contracts.gen";
import type { GenerationFailure } from "@/types/api/types.gen";
import { StreamingError } from "../streaming/chatStream.errors";

const STREAM_FAILURE_PHASES = Object.values(STREAM_FAILURE_PHASE);

/**
 * Records a failure of a chat that has no session yet, so no server record of it exists. Fields the
 * backend did not report stay absent; the server assigns the source again when the message is saved.
 */
export const toClientReportedFailure = (streamError: unknown): GenerationFailure => {
  if (!(streamError instanceof StreamingError)) return { source: GENERATION_FAILURE_SOURCE.CLIENT_REPORTED };
  const { error_id, error_code, context } = streamError.response;
  const phase = STREAM_FAILURE_PHASES.find((candidate) => candidate === context?.phase);
  return {
    source: GENERATION_FAILURE_SOURCE.CLIENT_REPORTED,
    error_id,
    error_code,
    ...(phase === undefined ? {} : { phase }),
  };
};
