import { describe, expect, it } from "vitest";
import { decodeMini62IdToUuid, encodeUuidToMini62Id, isMini62Id } from "./mini62Id";

describe("mini62Id", () => {
  it("encodes deterministic fixed vectors", () => {
    expect(encodeUuidToMini62Id("wf", "00000000-0000-4000-8000-000000000001")).toBe("wf_1VgEh72lXvTXkH");
    expect(encodeUuidToMini62Id("wf", "00000000-0000-4000-8000-00000000000d")).toBe("wf_1VgEh72lXvTXkT");
  });

  it("round-trips UUID v4", () => {
    const uuid = "ffffffff-ffff-4fff-bfff-ffffffffffff";
    const encoded = encodeUuidToMini62Id("wf", uuid);
    expect(encoded).toBe("wf_7n42DGM5PW9UTFKxP3NWYh");
    expect(decodeMini62IdToUuid("wf", encoded)).toBe(uuid);
  });

  it("accepts UUID passthrough when decoding", () => {
    const uuid = "00000000-0000-4000-8000-000000000001";
    expect(decodeMini62IdToUuid("wf", uuid)).toBe(uuid);
  });

  it("rejects invalid prefix", () => {
    expect(() => decodeMini62IdToUuid("wf", "chat_1VgEh72lXvTXkH")).toThrow("wf_");
  });

  it("checks Mini62ID format", () => {
    expect(isMini62Id("wf", "wf_1VgEh72lXvTXkH")).toBe(true);
    expect(isMini62Id("wf", "wf_invalid-*")).toBe(false);
    expect(isMini62Id("wf", "chat_1VgEh72lXvTXkH")).toBe(false);
  });
});
