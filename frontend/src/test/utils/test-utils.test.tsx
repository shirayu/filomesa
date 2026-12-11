import { describe, expect, it, vi } from "vitest";
import { createMockMutationResult, createMockQuerySuccess } from "./test-utils";

describe("typed frontend test fixtures", () => {
  it("provides complete query defaults and preserves explicit overrides", () => {
    const refetch = vi.fn();
    const query = createMockQuerySuccess({ value: "default" }, { refetch });

    expect(query.status).toBe("success");
    expect(query.data).toEqual({ value: "default" });
    query.refetch();
    expect(refetch).toHaveBeenCalledOnce();
  });

  it("provides complete mutation defaults and records typed mock calls", () => {
    const mutate = vi.fn();
    const mutation = createMockMutationResult<{ id: string }, Error, { name: string }>({ mutate });

    expect(mutation.status).toBe("idle");
    mutation.mutate({ name: "fixture" });
    expect(mutate).toHaveBeenCalledWith({ name: "fixture" });
  });
});
