import { describe, expect, it } from "vitest";
import { trustedDurationMilliseconds, trustedWireModelId } from "@/types/semantic-types.gen";
import { advanceElapsedAnchors, type ElapsedAnchors } from "./loadingElapsedAnchors";
import type { RunningModelsFrame } from "./runningModelsFrame";

const b = trustedWireModelId("b");
const noProgress = { progressFraction: null, message: null };

const frame = (opts: { running?: string[]; loading?: Record<string, number | null> }): RunningModelsFrame => {
  const loading = opts.loading ?? {};
  return {
    runningModels: new Set((opts.running ?? []).map(trustedWireModelId)),
    loadingModels: new Map(Object.keys(loading).map((k) => [trustedWireModelId(k), noProgress])),
    pausedModels: new Set(),
    startupElapsedByModel: new Map(
      Object.entries(loading).flatMap(([k, v]) =>
        v === null ? [] : [[trustedWireModelId(k), trustedDurationMilliseconds(v)] as const],
      ),
    ),
    catalogRefreshRequired: false,
  };
};

const step = (prev: ElapsedAnchors, f: RunningModelsFrame, now: number) => advanceElapsedAnchors(prev, f, now);

describe("advanceElapsedAnchors", () => {
  it("anchors a new loading model at the reported elapsed time", () => {
    const { anchors, completed } = step(new Map(), frame({ loading: { b: 4000 } }), 1000);
    expect(anchors.get(b)).toEqual({ elapsedMs: 4000, receivedAtMs: 1000 });
    expect(completed).toEqual([]);
  });

  it("falls back to the first observation when the field is missing and keeps it", () => {
    const first = step(new Map(), frame({ loading: { b: null } }), 1000);
    expect(first.anchors.get(b)).toEqual({ elapsedMs: 0, receivedAtMs: 1000 });
    const second = step(first.anchors, frame({ loading: { b: null } }), 6000);
    expect(second.anchors.get(b)).toEqual({ elapsedMs: 0, receivedAtMs: 1000 });
  });

  it("does not rewind when a reconnect reports a smaller elapsed time", () => {
    const first = step(new Map(), frame({ loading: { b: 10_000 } }), 1000);
    const second = step(first.anchors, frame({ loading: { b: 2000 } }), 6000);
    expect(second.anchors.get(b)).toEqual({ elapsedMs: 10_000, receivedAtMs: 1000 });
  });

  it("advances when the reported elapsed time exceeds the derived one", () => {
    const first = step(new Map(), frame({ loading: { b: 1000 } }), 1000);
    const second = step(first.anchors, frame({ loading: { b: 9000 } }), 3000);
    expect(second.anchors.get(b)).toEqual({ elapsedMs: 9000, receivedAtMs: 3000 });
  });

  it("completes a loading model that becomes ready with the anchor-derived duration", () => {
    const first = step(new Map(), frame({ loading: { b: 3000 } }), 1000);
    const { anchors, completed } = step(first.anchors, frame({ running: ["b"] }), 5000);
    expect(completed).toEqual([{ modelId: b, durationMs: 7000 }]);
    expect(anchors.size).toBe(0);
  });

  it("does not complete a model that was never loading or that vanished", () => {
    expect(step(new Map(), frame({ running: ["b"] }), 1000).completed).toEqual([]);
    const first = step(new Map(), frame({ loading: { b: 0 } }), 1000);
    const gone = step(first.anchors, frame({}), 2000);
    expect(gone.completed).toEqual([]);
    expect(gone.anchors.size).toBe(0);
  });
});
