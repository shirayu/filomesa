/**
 * Regression tests for real-time streaming display and post-stream flicker.
 *
 * Background: useDeferredValue reduces render cost during chat history switches. The deferred
 * values were used for
 * itemContent AND totalCount, so streaming updates were delayed before reaching the DOM.
 *
 * During loading or streaming, the component bypasses the deferred values and reads
 * messages/chatTree/activeMessageId directly.
 *
 * Fix 2: replaced the isLoading/streamingMessageId flag with a referential equality check
 * (deferredMessagesRaw === messages). The props-based flag lagged one render behind the
 * chatTree update on completion, causing a one-frame flicker: the tree was already updated
 * to isStreaming:false but the bypass had already been lifted, so the stale deferredMessages
 * (still showing isStreaming:true content) was briefly rendered before React caught up.
 *
 * Strategy: jsdom resolves useDeferredValue synchronously, so we test the logical invariant:
 * content passed as props is always visible in the rendered output, at every lifecycle phase.
 */
import { render, screen } from "@testing-library/react";
import type * as React from "react";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/components/ui/markdown", () => ({
  Markdown: ({ children }: { children: string }) => <div data-testid="markdown">{children}</div>,
}));

vi.mock("virtua", () => ({
  VList: ({ children, data, ...props }: React.PropsWithChildren<{ className?: string; data?: unknown }>) => (
    <div data-testid="vlist" {...(props.className ? { className: props.className } : {})}>
      {(() => {
        const childArray = Array.isArray(children) ? children : [children];
        const renderChild = childArray.find(
          (child): child is (item: unknown, index: number) => React.ReactNode => typeof child === "function",
        );
        const otherChildren = childArray.filter((child) => typeof child !== "function");
        if (typeof renderChild === "function" && Array.isArray(data)) {
          return [...data.map((item: unknown, index: number) => renderChild(item, index)), ...otherChildren];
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

describe("MessageList – streaming real-time display", () => {
  it("renders current content immediately on first streaming render", () => {
    const message = createTestMessage({
      id: "msg-1",
      role: "assistant",
      parts: [{ type: "text", text: "hello world" }],
      isStreaming: true,
    });

    render(
      <MessageList
        {...createProps([message], {
          isLoading: true,
          streamingMessageId: buildMessageId("msg-1"),
        })}
      />,
    );

    expect(screen.getByText("hello world")).toBeInTheDocument();
  });

  it("reflects updated streaming content on re-render without delay", () => {
    const first = createTestMessage({
      id: "msg-1",
      role: "assistant",
      parts: [{ type: "text", text: "partial" }],
      isStreaming: true,
    });

    const { rerender } = render(
      <MessageList
        {...createProps([first], {
          isLoading: true,
          streamingMessageId: buildMessageId("msg-1"),
        })}
      />,
    );

    const updated: Message = {
      ...first,
      parts: [{ type: "text", text: "partial content extended" }],
    };
    rerender(
      <MessageList
        {...createProps([updated], {
          isLoading: true,
          streamingMessageId: buildMessageId("msg-1"),
        })}
      />,
    );

    expect(screen.getByText("partial content extended")).toBeInTheDocument();
    expect(screen.queryByText("partial")).not.toBeInTheDocument();
  });

  it("renders a new assistant message added during streaming (totalCount must increase immediately)", () => {
    const userMsg = createTestMessage({
      id: "user-1",
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
    });

    const { rerender } = render(
      <MessageList
        {...createProps([userMsg], {
          isLoading: true,
          streamingMessageId: null,
        })}
      />,
    );

    // Simulate the assistant message appearing mid-stream.
    const assistantMsg = createTestMessage({
      id: "assistant-1",
      role: "assistant",
      parts: [{ type: "text", text: "Hi there" }],
      isStreaming: true,
      parent_chat_message_id: "user-1",
    });

    rerender(
      <MessageList
        {...createProps([userMsg, assistantMsg], {
          isLoading: true,
          streamingMessageId: buildMessageId("assistant-1"),
        })}
      />,
    );

    expect(screen.getByText("Hi there")).toBeInTheDocument();
  });

  it("renders finished messages correctly when not streaming", () => {
    const message = createTestMessage({
      id: "msg-1",
      role: "assistant",
      parts: [{ type: "text", text: "finished response" }],
      isStreaming: false,
    });

    render(
      <MessageList
        {...createProps([message], {
          isLoading: false,
          streamingMessageId: null,
        })}
      />,
    );

    expect(screen.getByText("finished response")).toBeInTheDocument();
  });

  it("applies streaming marker only to the assistant message, not user messages", () => {
    const userMsg = createTestMessage({ id: "user-1", role: "user", text: "Hello" });
    const assistantMsg = createTestMessage({
      id: "assistant-1",
      role: "assistant",
      parts: [{ type: "text", text: "Hi" }],
      isStreaming: true,
      parent_chat_message_id: "user-1",
    });

    render(
      <MessageList
        {...createProps([userMsg, assistantMsg], {
          isLoading: true,
          streamingMessageId: buildMessageId("assistant-1"),
        })}
      />,
    );

    const streamingItems = document.querySelectorAll('[data-streaming="true"]');
    expect(streamingItems).toHaveLength(1);
    expect(streamingItems[0]).toHaveTextContent("Hi");
  });

  it("does not apply streaming marker to user message when assistant message not yet added", () => {
    const userMsg = createTestMessage({ id: "user-1", role: "user", text: "Hello" });

    render(
      <MessageList
        {...createProps([userMsg], {
          isLoading: true,
          streamingMessageId: null,
        })}
      />,
    );

    expect(document.querySelector('[data-streaming="true"]')).toBeNull();
  });

  it("shows final content immediately when streaming completes (no flicker on finish)", () => {
    // Regression for: isLoading/streamingMessageId props lag one render behind the chatTree
    // update, so the bypass was lifted before deferredMessages caught up, causing a flicker.
    // Fix: bypass is driven by referential equality (deferredRaw === messages) instead.
    const streaming = createTestMessage({
      id: "msg-1",
      role: "assistant",
      parts: [{ type: "text", text: "full response text" }],
      isStreaming: true,
    });

    const { rerender } = render(
      <MessageList
        {...createProps([streaming], {
          isLoading: true,
          streamingMessageId: buildMessageId("msg-1"),
        })}
      />,
    );

    // Simulate what happens when the stream finishes:
    // chatTree is updated first (isStreaming: false, final content locked in),
    // then isLoading and streamingMessageId are cleared in the same render.
    const finished: Message = { ...streaming, isStreaming: false };
    rerender(
      <MessageList
        {...createProps([finished], {
          isLoading: false,
          streamingMessageId: null,
        })}
      />,
    );

    // The final content must be visible — no stale/empty flash.
    expect(screen.getByText("full response text")).toBeInTheDocument();
  });
});
