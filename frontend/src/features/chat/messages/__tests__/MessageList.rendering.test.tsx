import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";

// Mock react-i18next
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/components/ui/markdown", () => ({
  Markdown: ({ children }: { children: string }) => <div data-testid="markdown">{children}</div>,
}));

// Mock virtua VList — jsdom has no layout engine so VList renders nothing.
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

import type { Message } from "@/types/chat";
import { MessageList } from "../display/MessageList";
import { createProps, createTestMessage } from "./MessageList.test-setup";

beforeAll(() => {
  Object.defineProperty(window.HTMLElement.prototype, "scrollIntoView", {
    configurable: true,
    value: vi.fn(),
  });
});

describe("MessageList - Rendering", () => {
  it("should render multiple messages with content", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "user-message",
        role: "user",
        parts: [{ type: "text", text: "Hello from user" }],
        created_at: "2024-01-01T00:00:00Z",
      }),
      createTestMessage({
        id: "assistant-message",
        role: "assistant",
        parts: [{ type: "text", text: "Hello from assistant" }],
        created_at: "2024-01-02T00:00:00Z",
      }),
    ];

    render(<MessageList {...createProps(messages)} />);

    expect(screen.getAllByText("Hello from user")[0]).toBeInTheDocument();
    expect(screen.getAllByText("Hello from assistant")[0]).toBeInTheDocument();
  });

  it("calls onScrollReady with scroll handler", () => {
    const onScrollReady = vi.fn();
    render(<MessageList {...createProps([], { onScrollReady })} />);

    expect(onScrollReady).toHaveBeenCalledTimes(1);
    const [scrollHandler] = onScrollReady.mock.calls[0];
    expect(typeof scrollHandler).toBe("function");
  });

  it("calls onRelativeNavigationReady with prev/next jump handlers, no-op on an empty session", () => {
    const onRelativeNavigationReady = vi.fn();
    render(<MessageList {...createProps([], { onRelativeNavigationReady })} />);

    expect(onRelativeNavigationReady).toHaveBeenCalledTimes(1);
    const [navigation] = onRelativeNavigationReady.mock.calls[0];
    expect(typeof navigation.jumpToPreviousMessage).toBe("function");
    expect(typeof navigation.jumpToNextMessage).toBe("function");

    // An empty message list must not throw when a shortcut fires anyway (e.g. new
    // session, still loading).
    expect(() => navigation.jumpToPreviousMessage()).not.toThrow();
    expect(() => navigation.jumpToNextMessage()).not.toThrow();
  });

  it("shows pause auto-scroll button during streaming", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "assistant-streaming",
        role: "assistant",
        parts: [
          { type: "text", text: "Streaming" },
          { type: "reasoning", thinking: "Reasoning detail" },
        ],
        isStreaming: true,
      }),
    ];

    render(
      <MessageList
        {...createProps(messages, {
          streamingMessageId: buildMessageId("assistant-streaming"),
        })}
      />,
    );

    expect(screen.getByRole("button", { name: "chat.generation.pauseAutoScroll" })).toBeInTheDocument();
  });

  it("keeps reasoning expanded when pausing auto-scroll", async () => {
    const user = userEvent.setup();
    const messages: Message[] = [
      createTestMessage({
        id: "assistant-streaming",
        role: "assistant",
        parts: [
          { type: "text", text: "Streaming" },
          { type: "reasoning", thinking: "Reasoning detail" },
        ],
        isStreaming: true,
      }),
    ];

    render(
      <MessageList
        {...createProps(messages, {
          streamingMessageId: buildMessageId("assistant-streaming"),
        })}
      />,
    );

    const summary = screen.getByText("chat.reasoning.title");
    await user.click(summary);
    expect(screen.getByText("Reasoning detail")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "chat.generation.pauseAutoScroll" }));

    expect(screen.getByText("Reasoning detail")).toBeInTheDocument();
  });

  it("opens session search, highlights matches, and keeps the query after closing", async () => {
    const user = userEvent.setup();
    const onMessageSearchOpenReady = vi.fn();
    const messages: Message[] = [
      createTestMessage({
        id: "first-message",
        role: "user",
        parts: [{ type: "text", text: "Hello from the first message" }],
      }),
      createTestMessage({
        id: "second-message",
        role: "user",
        parts: [{ type: "text", text: "Hello from the second message" }],
      }),
    ];

    const { container } = render(<MessageList {...createProps(messages, { onMessageSearchOpenReady })} />);
    const [openSearch] = onMessageSearchOpenReady.mock.calls[0];

    act(() => openSearch?.());
    const input = screen.getByTestId("message-search-input");
    await user.type(input, "hello");

    expect(screen.getByTestId("message-search-count")).toHaveTextContent("chat.messageSearch.matchCount");
    expect(container.querySelectorAll("mark")).toHaveLength(2);
    expect(container.querySelector("mark")?.className).toContain("ring-2");

    await user.click(screen.getByRole("button", { name: "chat.messageSearch.close" }));
    expect(screen.queryByTestId("message-search-input")).not.toBeInTheDocument();

    act(() => openSearch?.());
    expect(screen.getByTestId("message-search-input")).toHaveValue("hello");
  });

  it("shows a no-match message and a destructive input state", async () => {
    const user = userEvent.setup();
    const onMessageSearchOpenReady = vi.fn();
    const messages: Message[] = [
      createTestMessage({ id: "message", role: "user", parts: [{ type: "text", text: "Available content" }] }),
    ];

    render(<MessageList {...createProps(messages, { onMessageSearchOpenReady })} />);
    act(() => onMessageSearchOpenReady.mock.calls[0]?.[0]?.());
    const input = screen.getByTestId("message-search-input");
    await user.type(input, "missing phrase");

    expect(screen.getByTestId("message-search-count")).toHaveTextContent("chat.messageSearch.noMatches");
    expect(input).toHaveAttribute("aria-invalid", "true");
  });
});
