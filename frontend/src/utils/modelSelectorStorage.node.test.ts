import { describe, expect, it } from "vitest";
import {
  bytesToGib,
  DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
  fromApiFilterSortState,
  gibToBytes,
  toApiFilterSortState,
} from "./modelSelectorStorage";

describe("gibToBytes / bytesToGib", () => {
  it("round-trips whole GiB values", () => {
    expect(bytesToGib(gibToBytes(4))).toBe(4);
    expect(bytesToGib(gibToBytes(64))).toBe(64);
  });

  it("converts fractional GiB values to bytes", () => {
    expect(gibToBytes(1)).toBe(1024 ** 3);
  });
});

describe("server filter state contract", () => {
  it("round-trips the generated snake-case API contract", () => {
    const state = {
      ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
      capabilityFilter: "image_input" as const,
      providerId: null,
      labelFilterMode: "specific" as const,
      labelId: null,
      sizeRange: { minBytes: gibToBytes(4), maxBytes: gibToBytes(20) },
    };
    expect(fromApiFilterSortState(toApiFilterSortState(state))).toEqual(state);
  });
});
