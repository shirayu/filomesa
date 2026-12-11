/**
 * Tests for generationProgressMessage selection logic in MessageList.
 *
 * showGenerationTime=false → null (no progress overlay)
 * showGenerationTime=true, streaming assistant → streaming message
 * keepGenerationTimeAfterCompletion=true → last assistant with timing metadata
 * keepGenerationTimeAfterCompletion=false + no streaming → null
 */
import { render, screen } from "@testing-library/react";
import type * as React from "react";
import { describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds } from "@/types/semantic-types.gen";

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

// Stub StreamingProgressIndicator so we can assert on its presence without timer side-effects
vi.mock("../components/StreamingProgressIndicator", () => ({
  StreamingProgressIndicator: ({
    isStreaming,
    showAfterCompletion,
  }: {
    isStreaming: boolean;
    showAfterCompletion: boolean;
  }) => (
    <div
      data-testid="streaming-progress"
      data-streaming={String(isStreaming)}
      data-show-after={String(showAfterCompletion)}
    />
  ),
}));

import type { Message } from "@/types/chat";
import { MessageList } from "../display/MessageList";
import { createProps, createTestMessage } from "./MessageList.test-setup";

const withMetadata = (msg: Message): Message => ({
  ...msg,
  generation_telemetry: {
    started_at: "2024-01-01T00:00:00.000Z",
    completed_at: "2024-01-01T00:00:02.000Z",
    time_to_first_token_ms: trustedDurationMilliseconds(200),
  },
});

describe("MessageList - generationProgressMessage selection", () => {
  it("does not render StreamingProgressIndicator when showGenerationTime=false", () => {
    const messages: Message[] = [createTestMessage({ id: "a1", role: "assistant", text: "Hello", isStreaming: true })];

    render(
      <MessageList
        {...createProps(messages, { streamingMessageId: buildMessageId("a1"), showGenerationTime: false })}
      />,
    );

    expect(screen.queryByTestId("streaming-progress")).not.toBeInTheDocument();
  });

  it("renders StreamingProgressIndicator with isStreaming=true during streaming", () => {
    const messages: Message[] = [
      createTestMessage({ id: "a1", role: "assistant", text: "Streaming…", isStreaming: true }),
    ];

    render(
      <MessageList
        {...createProps(messages, { streamingMessageId: buildMessageId("a1"), showGenerationTime: true })}
      />,
    );

    const indicator = screen.getByTestId("streaming-progress");
    expect(indicator).toBeInTheDocument();
    expect(indicator.dataset.streaming).toBe("true");
  });

  it("renders indicator with showAfterCompletion=true when keepGenerationTimeAfterCompletion=true and last assistant has metadata", () => {
    const messages: Message[] = [
      createTestMessage({ id: "u1", role: "user", text: "Hi" }),
      withMetadata(createTestMessage({ id: "a1", role: "assistant", text: "Done" })),
    ];

    render(
      <MessageList {...createProps(messages, { showGenerationTime: true, keepGenerationTimeAfterCompletion: true })} />,
    );

    const indicator = screen.getByTestId("streaming-progress");
    expect(indicator.dataset.streaming).toBe("false");
    expect(indicator.dataset.showAfter).toBe("true");
  });

  it("does not render indicator when keepGenerationTimeAfterCompletion=false and no streaming", () => {
    const messages: Message[] = [withMetadata(createTestMessage({ id: "a1", role: "assistant", text: "Done" }))];

    render(
      <MessageList
        {...createProps(messages, { showGenerationTime: true, keepGenerationTimeAfterCompletion: false })}
      />,
    );

    expect(screen.queryByTestId("streaming-progress")).not.toBeInTheDocument();
  });

  it("does not render indicator when last assistant has no timing metadata even with keepGenerationTimeAfterCompletion=true", () => {
    const messages: Message[] = [createTestMessage({ id: "a1", role: "assistant", text: "No metadata" })];

    render(
      <MessageList {...createProps(messages, { showGenerationTime: true, keepGenerationTimeAfterCompletion: true })} />,
    );

    expect(screen.queryByTestId("streaming-progress")).not.toBeInTheDocument();
  });

  it("user message as last item is skipped; earlier assistant with metadata is shown", () => {
    const messages: Message[] = [
      withMetadata(createTestMessage({ id: "a1", role: "assistant", text: "First reply" })),
      createTestMessage({ id: "u2", role: "user", text: "Follow-up" }),
    ];

    render(
      <MessageList {...createProps(messages, { showGenerationTime: true, keepGenerationTimeAfterCompletion: true })} />,
    );

    // The assistant message (a1) has metadata so progress is shown
    expect(screen.getByTestId("streaming-progress")).toBeInTheDocument();
  });
});
