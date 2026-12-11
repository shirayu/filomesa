import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { useMessageScroll } from "./useMessageScroll";

type MockIntersectionObserverEntry = {
  isIntersecting: boolean;
  intersectionRect: { width: number; height: number };
};

class MockIntersectionObserver {
  static instances: MockIntersectionObserver[] = [];
  callback: (entries: MockIntersectionObserverEntry[]) => void;
  observedTarget: unknown = null;
  disconnected = false;

  constructor(callback: (entries: MockIntersectionObserverEntry[]) => void) {
    this.callback = callback;
    MockIntersectionObserver.instances.push(this);
  }

  observe(target: unknown) {
    this.observedTarget = target;
  }

  unobserve() {
    this.observedTarget = null;
  }

  disconnect() {
    this.disconnected = true;
    this.observedTarget = null;
  }

  takeRecords() {
    return [];
  }

  emit(entry: MockIntersectionObserverEntry) {
    this.callback([entry]);
  }
}

const mockVListHandle = (overrides?: { scrollOffset?: number; scrollSize?: number; viewportSize?: number }) => ({
  scrollToIndex: vi.fn(),
  scrollBy: vi.fn(),
  scrollTo: vi.fn(),
  scrollOffset: overrides?.scrollOffset ?? 0,
  scrollSize: overrides?.scrollSize ?? 1000,
  viewportSize: overrides?.viewportSize ?? 400,
});

const makeElementWithRect = (rect: Partial<DOMRect>): HTMLElement => {
  const element = document.createElement("div");
  element.getBoundingClientRect = () =>
    DOMRect.fromRect({ x: rect.left ?? 0, y: rect.top ?? 0, width: rect.width ?? 0, height: rect.height ?? 0 });
  return element;
};

const makeTargetElement = (rect: Partial<DOMRect> = {}) =>
  makeElementWithRect({ top: 0, height: 100, left: 0, width: 100, ...rect });

const makeRootElement = (rect: Partial<DOMRect> = {}) =>
  makeElementWithRect({ top: 0, height: 400, left: 0, width: 400, ...rect });

describe("useMessageScroll - editing message visibility", () => {
  const originalIntersectionObserver = globalThis.IntersectionObserver;

  beforeEach(() => {
    vi.spyOn(globalThis, "requestAnimationFrame").mockImplementation((cb) => {
      cb(0);
      return 0;
    });
    vi.spyOn(globalThis, "cancelAnimationFrame").mockImplementation(() => {});
    MockIntersectionObserver.instances = [];
    // @ts-expect-error - test double narrower than the DOM lib type
    globalThis.IntersectionObserver = MockIntersectionObserver;
  });

  afterEach(() => {
    vi.clearAllMocks();
    globalThis.IntersectionObserver = originalIntersectionObserver;
  });

  const renderScroll = (messages: Message[], editingMessageId: MessageId | null) =>
    renderHook(() => useMessageScroll(messages, false, null, { editingMessageId }));

  it("becomes invisible when the target leaves the viewport with zero area and visible again on positive-area intersection", () => {
    const messages = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const { result, rerender } = renderScroll(messages, buildMessageId("msg1"));

    expect(result.current.isEditingMessageVisible).toBe(true);

    act(() => {
      result.current.editingViewportRef(makeRootElement());
      result.current.editingTargetRef(makeTargetElement());
    });
    rerender();

    const observer = MockIntersectionObserver.instances.at(-1)!;
    act(() => {
      observer.emit({ isIntersecting: false, intersectionRect: { width: 0, height: 0 } });
    });
    expect(result.current.isEditingMessageVisible).toBe(false);

    act(() => {
      observer.emit({ isIntersecting: true, intersectionRect: { width: 10, height: 10 } });
    });
    expect(result.current.isEditingMessageVisible).toBe(true);
  });

  it("treats a zero-area boundary intersection as invisible even when isIntersecting is true", () => {
    const messages = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const { result, rerender } = renderScroll(messages, buildMessageId("msg1"));

    act(() => {
      result.current.editingViewportRef(makeRootElement());
      result.current.editingTargetRef(makeTargetElement());
    });
    rerender();

    const observer = MockIntersectionObserver.instances.at(-1)!;
    act(() => {
      observer.emit({ isIntersecting: true, intersectionRect: { width: 0, height: 5 } });
    });
    expect(result.current.isEditingMessageVisible).toBe(false);
  });

  it("marks the editing target invisible when it unmounts before an observer notification", () => {
    const messages = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const { result, rerender } = renderScroll(messages, buildMessageId("msg1"));

    act(() => {
      result.current.editingViewportRef(makeRootElement());
      result.current.editingTargetRef(makeTargetElement());
    });
    rerender();
    const observer = MockIntersectionObserver.instances.at(-1)!;
    expect(result.current.isEditingMessageVisible).toBe(true);

    act(() => {
      result.current.editingTargetRef(null);
    });
    expect(result.current.isEditingMessageVisible).toBe(false);
    expect(observer.disconnected).toBe(true);
  });

  it("marks the editing target invisible when the viewport root unmounts before an observer notification", () => {
    const messages = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const { result, rerender } = renderScroll(messages, buildMessageId("msg1"));

    act(() => {
      result.current.editingViewportRef(makeRootElement());
      result.current.editingTargetRef(makeTargetElement());
    });
    rerender();
    const observer = MockIntersectionObserver.instances.at(-1)!;
    expect(result.current.isEditingMessageVisible).toBe(true);

    act(() => {
      result.current.editingViewportRef(null);
    });
    expect(result.current.isEditingMessageVisible).toBe(false);
    expect(observer.disconnected).toBe(true);
  });

  it("disconnects observer and restores default visibility when editing is cancelled (id becomes null)", () => {
    const messages = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const initialEditingMessageId: MessageId | null = buildMessageId("msg1");
    const { result, rerender } = renderHook<
      ReturnType<typeof useMessageScroll>,
      { editingMessageId: MessageId | null }
    >(({ editingMessageId }) => useMessageScroll(messages, false, null, { editingMessageId }), {
      initialProps: { editingMessageId: initialEditingMessageId },
    });

    act(() => {
      result.current.editingViewportRef(makeRootElement());
      result.current.editingTargetRef(makeTargetElement());
    });
    rerender({ editingMessageId: buildMessageId("msg1") });
    const observer = MockIntersectionObserver.instances.at(-1)!;
    act(() => {
      observer.emit({ isIntersecting: false, intersectionRect: { width: 0, height: 0 } });
    });
    expect(result.current.isEditingMessageVisible).toBe(false);

    rerender({ editingMessageId: null });
    expect(result.current.isEditingMessageVisible).toBe(true);
    expect(observer.disconnected).toBe(true);
  });

  it("resets visibility and observer when the editing message id changes to a different message", () => {
    const messages = [
      createTestMessage({ id: "msg1", role: "user", text: "Hello" }),
      createTestMessage({ id: "msg2", role: "user", text: "World" }),
    ];
    const { result, rerender } = renderHook(
      ({ editingMessageId }: { editingMessageId: MessageId }) =>
        useMessageScroll(messages, false, null, { editingMessageId }),
      { initialProps: { editingMessageId: buildMessageId("msg1") } },
    );

    act(() => {
      result.current.editingViewportRef(makeRootElement());
      result.current.editingTargetRef(makeTargetElement());
    });
    rerender({ editingMessageId: buildMessageId("msg1") });
    const firstObserver = MockIntersectionObserver.instances.at(-1)!;
    act(() => {
      firstObserver.emit({ isIntersecting: false, intersectionRect: { width: 0, height: 0 } });
    });
    expect(result.current.isEditingMessageVisible).toBe(false);

    rerender({ editingMessageId: buildMessageId("msg2") });
    expect(firstObserver.disconnected).toBe(true);
    expect(result.current.isEditingMessageVisible).toBe(true);
  });

  it("scrollToEditingMessage performs an exact scrollBy alignment when the target is already mounted", () => {
    const messages = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const mock = mockVListHandle();
    const { result, rerender } = renderScroll(messages, buildMessageId("msg1"));
    // @ts-expect-error - Mocking VListHandle
    result.current.vListRef.current = mock;

    act(() => {
      result.current.editingViewportRef(makeRootElement({ top: 0, height: 400 }));
      result.current.editingTargetRef(makeTargetElement({ top: 500, height: 100 }));
    });
    rerender();

    act(() => {
      result.current.scrollToEditingMessage();
    });

    // target center = 550, root center = 200 -> delta = 350
    expect(mock.scrollBy).toHaveBeenCalledWith(350);
    expect(mock.scrollToIndex).not.toHaveBeenCalled();
  });

  it("scrollToEditingMessage scrolls to the virtualized index and aligns precisely once the target mounts", () => {
    const messages = [
      createTestMessage({ id: "msg1", role: "user", text: "Hello" }),
      createTestMessage({ id: "msg2", role: "user", text: "World" }),
    ];
    const mock = mockVListHandle();
    const { result, rerender } = renderScroll(messages, buildMessageId("msg2"));
    // @ts-expect-error - Mocking VListHandle
    result.current.vListRef.current = mock;

    act(() => {
      result.current.editingViewportRef(makeRootElement({ top: 0, height: 400 }));
    });
    rerender();

    act(() => {
      result.current.scrollToEditingMessage();
    });
    expect(mock.scrollToIndex).toHaveBeenCalledWith(1, { align: "center" });
    expect(mock.scrollBy).not.toHaveBeenCalled();

    mock.scrollBy.mockClear();
    act(() => {
      result.current.editingTargetRef(makeTargetElement({ top: 500, height: 100 }));
    });
    rerender();

    expect(mock.scrollBy).toHaveBeenCalledWith(350);
  });

  it("does not change isAutoScrollPaused or shouldFollow evidence around a jump while paused", () => {
    const messages = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const mock = mockVListHandle({ scrollOffset: 100, scrollSize: 1000, viewportSize: 400 });
    const { result, rerender } = renderScroll(messages, buildMessageId("msg1"));
    // @ts-expect-error - Mocking VListHandle
    result.current.vListRef.current = mock;

    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);

    act(() => {
      result.current.editingViewportRef(makeRootElement());
      result.current.editingTargetRef(makeTargetElement());
    });
    rerender();

    act(() => {
      result.current.scrollToEditingMessage();
    });

    expect(result.current.isAutoScrollPaused).toBe(true);
  });

  it("cancels a pending virtualized jump when the editing message is cancelled before mount", () => {
    const messages = [
      createTestMessage({ id: "msg1", role: "user", text: "Hello" }),
      createTestMessage({ id: "msg2", role: "user", text: "World" }),
    ];
    const mock = mockVListHandle();
    const initialEditingMessageId: MessageId | null = buildMessageId("msg2");
    const { result, rerender } = renderHook<
      ReturnType<typeof useMessageScroll>,
      { editingMessageId: MessageId | null }
    >(({ editingMessageId }) => useMessageScroll(messages, false, null, { editingMessageId }), {
      initialProps: { editingMessageId: initialEditingMessageId },
    });
    // @ts-expect-error - Mocking VListHandle
    result.current.vListRef.current = mock;

    act(() => {
      result.current.editingViewportRef(makeRootElement());
    });
    rerender({ editingMessageId: buildMessageId("msg2") });

    act(() => {
      result.current.scrollToEditingMessage();
    });
    expect(mock.scrollToIndex).toHaveBeenCalledWith(1, { align: "center" });

    rerender({ editingMessageId: null });

    mock.scrollBy.mockClear();
    act(() => {
      result.current.editingTargetRef(makeTargetElement());
    });
    expect(mock.scrollBy).not.toHaveBeenCalled();
  });
});
