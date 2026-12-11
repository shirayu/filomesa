import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("virtua", () => ({
  VList: ({ children, data, ...props }: React.PropsWithChildren<{ className?: string; data?: unknown }>) => (
    <div data-testid="vlist" {...(props.className ? { className: props.className } : {})}>
      {(() => {
        const childArray = Array.isArray(children) ? children : [children];
        const renderChild = childArray.find((child) => typeof child === "function");
        const otherChildren = childArray.filter((child) => typeof child !== "function");

        if (typeof renderChild === "function" && Array.isArray(data)) {
          return [...data.map((item, index) => renderChild(item, index)), ...otherChildren];
        }

        return children;
      })()}
    </div>
  ),
}));

import { MessageList } from "../display/MessageList";
import { createProps, createTestMessage } from "./MessageList.test-setup";

type MockIntersectionObserverEntry = {
  isIntersecting: boolean;
  intersectionRect: { width: number; height: number };
};

class MockIntersectionObserver {
  static instances: MockIntersectionObserver[] = [];
  callback: (entries: MockIntersectionObserverEntry[]) => void;

  constructor(callback: (entries: MockIntersectionObserverEntry[]) => void) {
    this.callback = callback;
    MockIntersectionObserver.instances.push(this);
  }

  observe() {}
  unobserve() {}
  disconnect() {}
  takeRecords() {
    return [];
  }

  emit(entry: MockIntersectionObserverEntry) {
    this.callback([entry]);
  }
}

beforeAll(() => {
  Object.defineProperty(window.HTMLElement.prototype, "scrollIntoView", {
    configurable: true,
    value: vi.fn(),
  });
});

describe("MessageList - editing offscreen indicator wiring", () => {
  const originalIntersectionObserver = globalThis.IntersectionObserver;

  beforeEach(() => {
    MockIntersectionObserver.instances = [];
    // @ts-expect-error - test double narrower than the DOM lib type
    globalThis.IntersectionObserver = MockIntersectionObserver;
    return () => {
      globalThis.IntersectionObserver = originalIntersectionObserver;
    };
  });

  it("shows the offscreen indicator once the branded editing target reports zero-area intersection, and clicking it does not throw", async () => {
    const user = userEvent.setup();
    const message = createTestMessage({
      id: "editing-wiring",
      role: "user",
      parts: [{ type: "text", text: "Original draft" }],
    });
    render(<MessageList {...createProps([message])} />);

    await user.click(screen.getByRole("button", { name: "chat.actions.edit" }));
    expect(await screen.findByRole("textbox", { name: "chat.actions.edit" })).toBeInTheDocument();

    expect(screen.queryByRole("button", { name: "chat.edit.offscreenIndicator" })).not.toBeInTheDocument();

    const observer = MockIntersectionObserver.instances.at(-1);
    expect(observer).toBeDefined();
    act(() => {
      observer?.emit({ isIntersecting: false, intersectionRect: { width: 0, height: 0 } });
    });

    const indicator = await screen.findByRole("button", { name: "chat.edit.offscreenIndicator" });
    expect(indicator.closest("[data-inline-message-editor-interaction='retain']")).toBeInTheDocument();
    await user.click(indicator);
    expect(indicator).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "chat.actions.edit" })).toBeInTheDocument();
  });

  it("hides the offscreen indicator again once the editing target reports a positive-area intersection", async () => {
    const user = userEvent.setup();
    const message = createTestMessage({
      id: "editing-wiring-visible",
      role: "user",
      parts: [{ type: "text", text: "Original draft" }],
    });
    render(<MessageList {...createProps([message])} />);

    await user.click(screen.getByRole("button", { name: "chat.actions.edit" }));
    await screen.findByRole("textbox", { name: "chat.actions.edit" });
    const observer = MockIntersectionObserver.instances.at(-1);
    act(() => {
      observer?.emit({ isIntersecting: false, intersectionRect: { width: 0, height: 0 } });
    });
    await screen.findByRole("button", { name: "chat.edit.offscreenIndicator" });

    act(() => {
      observer?.emit({ isIntersecting: true, intersectionRect: { width: 20, height: 20 } });
    });
    expect(screen.queryByRole("button", { name: "chat.edit.offscreenIndicator" })).not.toBeInTheDocument();
  });

  it("does not show the offscreen indicator when no message is being edited", () => {
    const message = createTestMessage({
      id: "not-editing",
      role: "user",
      parts: [{ type: "text", text: "Not editing" }],
    });
    render(<MessageList {...createProps([message])} />);

    expect(screen.queryByRole("button", { name: "chat.edit.offscreenIndicator" })).not.toBeInTheDocument();
  });
});
