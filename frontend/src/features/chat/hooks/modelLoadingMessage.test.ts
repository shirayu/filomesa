import { describe, expect, it } from "vitest";
import type { ModelLoadingStreamEvent } from "@/types/api/types.gen";
import { appendModelLoadingMessage } from "./modelLoadingMessage";

describe("appendModelLoadingMessage", () => {
  it("joins loading text streamed in fragments", () => {
    const fragments = ["-----", "-----", "\n", "llama", "-swap load", "ing model: ", "test-model"];
    const result = fragments.reduce<ModelLoadingStreamEvent | null>(
      (previous, message) =>
        appendModelLoadingMessage(previous, { type: "model_loading", message, queue_position: null }),
      null,
    );

    expect(result?.message).toBe("----------\nllama-swap loading model: test-model");
    expect(result?.queue_position).toBeNull();
  });

  it("keeps repeated queue heartbeats from duplicating the status and clears at stream completion", () => {
    const previous = { type: "model_loading" as const, message: "Queue position: #2", queue_position: 2 };
    const next = appendModelLoadingMessage(previous, {
      type: "model_loading",
      message: "Queue position: #2",
      queue_position: 2,
    });

    expect(next).toEqual(previous);
    expect(appendModelLoadingMessage(next, null)).toBeNull();
  });
});
