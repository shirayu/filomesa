import { act, renderHook } from "@testing-library/react";
import type { RefObject } from "react";
import { describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { useVisibleMessageRange, type VisibleRangeGeometry } from "./useVisibleMessageRange";

type FakeGeometry = {
  scrollOffset: number;
  viewportSize: number;
  itemOffsets: number[];
  itemSizes: number[];
};

const ITEM_COUNT = 6;
const ITEM_SIZE = 100;

const messages: Message[] = Array.from({ length: ITEM_COUNT }, (_, i) =>
  createTestMessage({ id: `m${i}`, role: "user", text: "" }),
);

const findItemIndexFor = (geometry: FakeGeometry) => (offset: number) => {
  for (let i = 0; i < geometry.itemOffsets.length; i += 1) {
    const start = geometry.itemOffsets[i] ?? 0;
    const size = geometry.itemSizes[i] ?? ITEM_SIZE;
    if (offset < start + size) return i;
  }
  return geometry.itemOffsets.length - 1;
};

const createFakeVListHandle = (geometry: FakeGeometry): VisibleRangeGeometry => ({
  scrollOffset: geometry.scrollOffset,
  viewportSize: geometry.viewportSize,
  findItemIndex: findItemIndexFor(geometry),
  getItemOffset: (index: number) => geometry.itemOffsets[index] ?? 0,
  getItemSize: (index: number) => geometry.itemSizes[index] ?? ITEM_SIZE,
});

const uniformGeometry = (overrides: Partial<FakeGeometry> = {}): FakeGeometry => ({
  scrollOffset: 0,
  viewportSize: 250,
  itemOffsets: Array.from({ length: ITEM_COUNT }, (_, i) => i * ITEM_SIZE),
  itemSizes: Array.from({ length: ITEM_COUNT }, () => ITEM_SIZE),
  ...overrides,
});

const renderTracker = (msgs: Message[], remountKey = "base") => {
  const vListRef: RefObject<VisibleRangeGeometry | null> = { current: null };
  const rendered = renderHook(
    ({ messages: msgsArg, remountKey: keyArg }: { messages: Message[]; remountKey: string }) =>
      useVisibleMessageRange(msgsArg, vListRef, keyArg),
    { initialProps: { messages: msgs, remountKey } },
  );
  return { rendered, vListRef };
};

describe("useVisibleMessageRange", () => {
  it("is null before the VList ref is measured", () => {
    const { rendered } = renderTracker(messages);
    expect(rendered.result.current.visibleMessageRange).toBeNull();
  });

  it("returns the top range when scrolled to the start", () => {
    const { rendered, vListRef } = renderTracker(messages);
    vListRef.current = createFakeVListHandle(uniformGeometry({ scrollOffset: 0, viewportSize: 250 }));

    act(() => rendered.result.current.handleVisibleRangeScroll());

    expect(rendered.result.current.visibleMessageRange).toEqual({
      startMessageId: buildMessageId("m0"),
      endMessageId: buildMessageId("m2"),
      startCoverage: 1,
      endCoverage: 0.5,
    });
  });

  it("reports the actual pixel overlap ratio for boundary rows instead of a binary 0/1 value", () => {
    // Fixture: scrollOffset=50 into item 0 (size 100) means only the bottom
    // 50px (50%) of item 0 is visible. viewportSize=220 means the viewport
    // bottom edge lands at offset 270, 70px (70%) into item 2 (offset 200-300).
    const { rendered, vListRef } = renderTracker(messages);
    vListRef.current = createFakeVListHandle(uniformGeometry({ scrollOffset: 50, viewportSize: 220 }));

    act(() => rendered.result.current.handleVisibleRangeScroll());

    expect(rendered.result.current.visibleMessageRange).toEqual({
      startMessageId: buildMessageId("m0"),
      endMessageId: buildMessageId("m2"),
      startCoverage: 0.5,
      endCoverage: 0.7,
    });
  });

  it("reports zero coverage instead of falling back to full coverage when a boundary row has no actual pixel overlap", () => {
    // findItemIndex can disagree with getItemOffset/getItemSize (e.g. a stale
    // index cache from the underlying VList), producing a "boundary" row that
    // does not actually overlap the viewport. Coverage must report that
    // faithfully as 0, not silently fall back to 1 (fully visible).
    const { rendered, vListRef } = renderTracker(messages);
    const geometry = uniformGeometry({ scrollOffset: 0, viewportSize: 250 });
    vListRef.current = {
      ...createFakeVListHandle(geometry),
      // getItemOffset/getItemSize disagree with findItemIndex for item 0: it
      // reports occupying [500, 600), entirely past the viewport's [0, 250).
      getItemOffset: (index: number) => (index === 0 ? 500 : (geometry.itemOffsets[index] ?? 0)),
    };

    act(() => rendered.result.current.handleVisibleRangeScroll());

    expect(rendered.result.current.visibleMessageRange).toEqual({
      startMessageId: buildMessageId("m0"),
      endMessageId: buildMessageId("m2"),
      startCoverage: 0,
      endCoverage: 0.5,
    });
  });

  it("returns a middle range for a mid-scroll offset", () => {
    const { rendered, vListRef } = renderTracker(messages);
    vListRef.current = createFakeVListHandle(uniformGeometry({ scrollOffset: 150, viewportSize: 150 }));

    act(() => rendered.result.current.handleVisibleRangeScroll());

    expect(rendered.result.current.visibleMessageRange).toEqual({
      startMessageId: buildMessageId("m1"),
      endMessageId: buildMessageId("m2"),
      startCoverage: 0.5,
      endCoverage: 1,
    });
  });

  it("returns the bottom range when scrolled to the end", () => {
    const { rendered, vListRef } = renderTracker(messages);
    vListRef.current = createFakeVListHandle(uniformGeometry({ scrollOffset: 400, viewportSize: 200 }));

    act(() => rendered.result.current.handleVisibleRangeScroll());

    expect(rendered.result.current.visibleMessageRange).toEqual({
      startMessageId: buildMessageId("m4"),
      endMessageId: buildMessageId("m5"),
      startCoverage: 1,
      endCoverage: 1,
    });
  });

  it("excludes the item immediately after an exact bottom-edge boundary", () => {
    const { rendered, vListRef } = renderTracker(messages);
    // viewport bottom edge lands exactly at item 2's start (offset 200): item 2
    // has zero intersection area and must not be included.
    vListRef.current = createFakeVListHandle(uniformGeometry({ scrollOffset: 100, viewportSize: 100 }));

    act(() => rendered.result.current.handleVisibleRangeScroll());

    expect(rendered.result.current.visibleMessageRange).toEqual({
      startMessageId: buildMessageId("m1"),
      endMessageId: buildMessageId("m1"),
      startCoverage: 1,
      endCoverage: 1,
    });
  });

  it("stays null for an empty message array", () => {
    const { rendered, vListRef } = renderTracker([]);
    vListRef.current = createFakeVListHandle(uniformGeometry());

    act(() => rendered.result.current.handleVisibleRangeScroll());

    expect(rendered.result.current.visibleMessageRange).toBeNull();
  });

  it("stays null while viewportSize is 0 (unmeasured mount)", () => {
    const { rendered, vListRef } = renderTracker(messages);
    vListRef.current = createFakeVListHandle(uniformGeometry({ viewportSize: 0 }));

    act(() => rendered.result.current.handleVisibleRangeScroll());

    expect(rendered.result.current.visibleMessageRange).toBeNull();
  });

  it("stays null for non-finite geometry", () => {
    const { rendered, vListRef } = renderTracker(messages);
    vListRef.current = createFakeVListHandle(uniformGeometry({ scrollOffset: Number.NaN }));

    act(() => rendered.result.current.handleVisibleRangeScroll());

    expect(rendered.result.current.visibleMessageRange).toBeNull();
  });

  it("clamps an out-of-range index computation into bounds", () => {
    const { rendered, vListRef } = renderTracker(messages);
    // viewportSize larger than total content: findItemIndex saturates at the last index.
    vListRef.current = createFakeVListHandle(uniformGeometry({ scrollOffset: 0, viewportSize: 10_000 }));

    act(() => rendered.result.current.handleVisibleRangeScroll());

    expect(rendered.result.current.visibleMessageRange).toEqual({
      startMessageId: buildMessageId("m0"),
      endMessageId: buildMessageId("m5"),
      startCoverage: 1,
      endCoverage: 1,
    });
  });

  it("retries measurement via requestAnimationFrame until the ref becomes available", () => {
    const pendingCallbacks: FrameRequestCallback[] = [];
    const rafSpy = vi.spyOn(globalThis, "requestAnimationFrame").mockImplementation((cb) => {
      pendingCallbacks.push(cb);
      return pendingCallbacks.length;
    });
    const flushOneFrame = () => {
      const cb = pendingCallbacks.shift();
      act(() => cb?.(0));
    };

    const { rendered, vListRef } = renderTracker(messages);
    expect(rendered.result.current.visibleMessageRange).toBeNull();
    expect(pendingCallbacks.length).toBeGreaterThan(0);

    // First retry frame still finds no ref: measurement stays null and a new
    // frame is scheduled instead of giving up immediately.
    flushOneFrame();
    expect(rendered.result.current.visibleMessageRange).toBeNull();
    expect(pendingCallbacks.length).toBeGreaterThan(0);

    vListRef.current = createFakeVListHandle(uniformGeometry({ scrollOffset: 0, viewportSize: 250 }));
    flushOneFrame();

    expect(rendered.result.current.visibleMessageRange).toEqual({
      startMessageId: buildMessageId("m0"),
      endMessageId: buildMessageId("m2"),
      startCoverage: 1,
      endCoverage: 0.5,
    });

    rafSpy.mockRestore();
  });

  it("re-measures when messages.length or remountKey changes", () => {
    const vListRef: RefObject<VisibleRangeGeometry | null> = { current: null };
    vListRef.current = createFakeVListHandle(uniformGeometry({ scrollOffset: 0, viewportSize: 250 }));

    const rendered = renderHook(
      ({ messages: msgsArg, remountKey }: { messages: Message[]; remountKey: string }) =>
        useVisibleMessageRange(msgsArg, vListRef, remountKey),
      { initialProps: { messages, remountKey: "base" } },
    );

    expect(rendered.result.current.visibleMessageRange).toEqual({
      startMessageId: buildMessageId("m0"),
      endMessageId: buildMessageId("m2"),
      startCoverage: 1,
      endCoverage: 0.5,
    });

    const grownMessages = [...messages, createTestMessage({ id: "m6", role: "user", text: "" })];
    rendered.rerender({ messages: grownMessages, remountKey: "other" });

    expect(rendered.result.current.visibleMessageRange).toEqual({
      startMessageId: buildMessageId("m0"),
      endMessageId: buildMessageId("m2"),
      startCoverage: 1,
      endCoverage: 0.5,
    });
  });
});
