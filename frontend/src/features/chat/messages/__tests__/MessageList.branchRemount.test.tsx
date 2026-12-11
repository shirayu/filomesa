import { render, screen } from "@testing-library/react";
import type React from "react";
import { useEffect, useRef } from "react";
import { beforeAll, describe, expect, it, vi } from "vitest";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/components/ui/markdown", () => ({
  Markdown: ({ children }: { children: string }) => <div data-testid="markdown">{children}</div>,
}));

// Mock virtua VList with a mount counter so tests can assert whether the
// component actually remounted (React key changed) vs. merely re-rendered.
let vlistMountCount = 0;
vi.mock("virtua", () => ({
  VList: ({ children, data, ...props }: React.PropsWithChildren<{ className?: string; data?: unknown }>) => {
    const hasMounted = useRef(false);
    useEffect(() => {
      if (!hasMounted.current) {
        hasMounted.current = true;
        vlistMountCount += 1;
      }
    }, []);

    return (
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
    );
  },
}));

import { testMessageId } from "@/features/chat/test-utils";
import type { Message } from "@/types/chat";
import { MessageList } from "../display/MessageList";
import { createProps, createTestMessage } from "./MessageList.test-setup";

beforeAll(() => {
  Object.defineProperty(window.HTMLElement.prototype, "scrollIntoView", {
    configurable: true,
    value: vi.fn(),
  });
});

describe("MessageList - VList remount on branch entry change", () => {
  it("does not remount when a message is appended to a plain branch", () => {
    const base: Message[] = [
      createTestMessage({ id: "m1", role: "user", text: "m1" }),
      createTestMessage({ id: "a1", role: "assistant", parent_chat_message_id: "m1", text: "a1" }),
    ];
    const { rerender } = render(<MessageList {...createProps(base)} />);
    vlistMountCount = 0;

    const appended: Message[] = [
      ...base,
      createTestMessage({ id: "m2", role: "user", parent_chat_message_id: "a1", text: "m2" }),
    ];
    rerender(<MessageList {...createProps(appended)} />);

    expect(vlistMountCount).toBe(0);
  });

  it("does not remount on a streaming content update", () => {
    const messages: Message[] = [
      createTestMessage({ id: "m1", role: "user", text: "m1" }),
      createTestMessage({
        id: "a1",
        role: "assistant",
        parent_chat_message_id: "m1",
        text: "partial",
        isStreaming: true,
      }),
    ];
    const { rerender } = render(
      <MessageList {...createProps(messages, { streamingMessageId: testMessageId("a1") })} />,
    );
    vlistMountCount = 0;

    const updated: Message[] = [
      messages[0]!,
      createTestMessage({
        id: "a1",
        role: "assistant",
        parent_chat_message_id: "m1",
        text: "partial content growing",
        isStreaming: true,
      }),
    ];
    rerender(<MessageList {...createProps(updated, { streamingMessageId: testMessageId("a1") })} />);

    expect(vlistMountCount).toBe(0);
  });

  it("remounts when switching to a sibling branch created by editing", () => {
    // m1 -> a1 -> m2 -> a2
    const base: Message[] = [
      createTestMessage({ id: "m1", role: "user", text: "m1" }),
      createTestMessage({ id: "a1", role: "assistant", parent_chat_message_id: "m1", text: "a1" }),
      createTestMessage({ id: "m2", role: "user", parent_chat_message_id: "a1", text: "m2" }),
      createTestMessage({ id: "a2", role: "assistant", parent_chat_message_id: "m2", text: "a2" }),
      // sibling branch produced by editing m2
      createTestMessage({
        id: "edited-m2",
        role: "user",
        parent_chat_message_id: "a1",
        text: "edited-m2",
        edited_source_message_id: testMessageId("m2"),
      }),
      createTestMessage({ id: "edited-a2", role: "assistant", parent_chat_message_id: "edited-m2", text: "edited-a2" }),
    ];
    const { rerender } = render(<MessageList {...createProps(base, { activeMessageId: testMessageId("a2") })} />);
    vlistMountCount = 0;

    rerender(<MessageList {...createProps(base, { activeMessageId: testMessageId("edited-a2") })} />);

    expect(vlistMountCount).toBe(1);
  });

  it("does not remount for a normal append after switching into an edited branch (long-conversation mid-edit)", () => {
    // m1 -> a1 -> m2 -> a2
    //                 └-> edited-m2 -> edited-a2
    const base: Message[] = [
      createTestMessage({ id: "m1", role: "user", text: "m1" }),
      createTestMessage({ id: "a1", role: "assistant", parent_chat_message_id: "m1", text: "a1" }),
      createTestMessage({ id: "m2", role: "user", parent_chat_message_id: "a1", text: "m2" }),
      createTestMessage({ id: "a2", role: "assistant", parent_chat_message_id: "m2", text: "a2" }),
      createTestMessage({
        id: "edited-m2",
        role: "user",
        parent_chat_message_id: "a1",
        text: "edited-m2",
        edited_source_message_id: testMessageId("m2"),
      }),
      createTestMessage({ id: "edited-a2", role: "assistant", parent_chat_message_id: "edited-m2", text: "edited-a2" }),
    ];
    const { rerender } = render(
      <MessageList {...createProps(base, { activeMessageId: testMessageId("edited-a2") })} />,
    );
    vlistMountCount = 0;

    const withAppend: Message[] = [
      ...base,
      createTestMessage({ id: "m3", role: "user", parent_chat_message_id: "edited-a2", text: "m3" }),
      createTestMessage({ id: "a3", role: "assistant", parent_chat_message_id: "m3", text: "a3" }),
    ];
    rerender(<MessageList {...createProps(withAppend, { activeMessageId: testMessageId("a3") })} />);

    expect(vlistMountCount).toBe(0);
  });

  it("shows the edited branch content after remount (regression: stale virtual-list state kept a switched branch stuck hidden)", () => {
    const base: Message[] = [
      createTestMessage({ id: "m1", role: "user", text: "m1" }),
      createTestMessage({ id: "a1", role: "assistant", parent_chat_message_id: "m1", text: "a1" }),
      createTestMessage({ id: "m2", role: "user", parent_chat_message_id: "a1", text: "m2" }),
      createTestMessage({ id: "a2", role: "assistant", parent_chat_message_id: "m2", text: "original_answer" }),
      createTestMessage({
        id: "edited-m2",
        role: "user",
        parent_chat_message_id: "a1",
        text: "edited-m2",
        edited_source_message_id: testMessageId("m2"),
      }),
      createTestMessage({
        id: "edited-a2",
        role: "assistant",
        parent_chat_message_id: "edited-m2",
        text: "edited_answer",
      }),
    ];
    const { rerender } = render(<MessageList {...createProps(base, { activeMessageId: testMessageId("a2") })} />);

    rerender(<MessageList {...createProps(base, { activeMessageId: testMessageId("edited-a2") })} />);

    expect(screen.getByText("edited_answer")).toBeVisible();
  });
});
