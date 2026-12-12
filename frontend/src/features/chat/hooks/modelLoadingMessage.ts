import type { ModelLoadingStreamEvent } from "@/types/api/types.gen";

/** Join provider loading-message fragments and avoid repeating an unchanged queue heartbeat. */
export const appendModelLoadingMessage = (
  previous: ModelLoadingStreamEvent | null,
  event: ModelLoadingStreamEvent | null,
): ModelLoadingStreamEvent | null => {
  if (event === null) return null;
  const previousMessage = previous?.message ?? "";
  const isRepeatedQueueHeartbeat =
    typeof event.queue_position === "number" && event.queue_position === previous?.queue_position;
  const message = isRepeatedQueueHeartbeat ? previousMessage : previousMessage + event.message;
  return { ...event, message };
};
