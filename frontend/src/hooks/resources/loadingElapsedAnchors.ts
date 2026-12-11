import { type DurationMilliseconds, trustedDurationMilliseconds, type WireModelId } from "@/types/semantic-types.gen";
import type { RunningModelsFrame } from "./runningModelsFrame";

/** Observed startup elapsed time at the client monotonic instant the frame arrived. */
export type ElapsedAnchor = { elapsedMs: DurationMilliseconds; receivedAtMs: number };

export type ElapsedAnchors = ReadonlyMap<WireModelId, ElapsedAnchor>;

export type CompletedStartup = { modelId: WireModelId; durationMs: DurationMilliseconds };

export const EMPTY_ELAPSED_ANCHORS: ElapsedAnchors = new Map();

/** Elapsed time at `nowMs`, derived only from monotonic client time (never wall-clock). */
export const anchorElapsedMs = (anchor: ElapsedAnchor, nowMs: number): DurationMilliseconds =>
  trustedDurationMilliseconds(anchor.elapsedMs + Math.max(0, nowMs - anchor.receivedAtMs));

/**
 * Advances anchors for one frame. A loading model keeps its anchor unless the reported elapsed time is larger than
 * the derived one (so reconnects never rewind the display); a missing report keeps the first observation as anchor.
 * Models that left loading drop their anchor; those that became ready report their observed duration.
 */
export function advanceElapsedAnchors(
  previous: ElapsedAnchors,
  frame: Pick<RunningModelsFrame, "runningModels" | "loadingModels" | "startupElapsedByModel">,
  nowMs: number,
): { anchors: ElapsedAnchors; completed: CompletedStartup[] } {
  const anchors = new Map<WireModelId, ElapsedAnchor>();
  for (const modelId of frame.loadingModels.keys()) {
    const existing = previous.get(modelId);
    const reported = frame.startupElapsedByModel.get(modelId);
    if (existing === undefined) {
      anchors.set(modelId, { elapsedMs: reported ?? trustedDurationMilliseconds(0), receivedAtMs: nowMs });
    } else if (reported !== undefined && reported > anchorElapsedMs(existing, nowMs)) {
      anchors.set(modelId, { elapsedMs: reported, receivedAtMs: nowMs });
    } else {
      anchors.set(modelId, existing);
    }
  }
  const completed: CompletedStartup[] = [];
  for (const [modelId, anchor] of previous) {
    if (frame.runningModels.has(modelId)) {
      completed.push({ modelId, durationMs: trustedDurationMilliseconds(anchorElapsedMs(anchor, nowMs)) });
    }
  }
  return { anchors, completed };
}
