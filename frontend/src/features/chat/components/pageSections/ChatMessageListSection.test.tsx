import { render, screen } from "@testing-library/react";
import type { ComponentProps } from "react";
import { describe, expect, it, vi } from "vitest";
import { ChatMessageListSection } from "./ChatMessageListSection";

vi.mock("@/features/chat/messages", () => ({
  MessageList: ({ view }: { view?: { className?: string } }) => (
    <div data-testid="message-list" className={view?.className} />
  ),
}));

type ChatMessageListSectionProps = ComponentProps<typeof ChatMessageListSection>;

const createProps = (overrides: Partial<ChatMessageListSectionProps> = {}): ChatMessageListSectionProps => ({
  structuredOutputActive: false,
  conversation: { messages: [], chatTree: { roots: [], nodeMap: new Map() }, activeMessageId: null },
  activity: { streamingMessageId: null, regeneratingMessageId: null, resendingMessageId: null },
  capabilities: {
    isLoading: false,
    canEditMessages: true,
  },
  controllers: {
    itemCommands: {
      onCopyMessage: vi.fn(),
      onRegenerate: vi.fn(),
      onEditMessage: vi.fn(),
    },
    viewport: {
      onSelectMessage: vi.fn(),
    },
  },
  isTempMode: false,
  ...overrides,
});

describe("ChatMessageListSection", () => {
  it("keeps the message area shrinkable so the outer viewport can own scrolling", () => {
    const { container } = render(<ChatMessageListSection {...createProps()} />);

    expect(container.firstChild).toHaveClass("min-h-0");
    expect(container.firstChild).toHaveClass("flex-1");
  });

  it("mounts the VList and shows no switch indicator when not switching", () => {
    render(<ChatMessageListSection {...createProps()} />);

    expect(screen.getByTestId("message-list")).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("shows safe provider diagnostics below the message list", () => {
    render(
      <ChatMessageListSection
        {...createProps({
          presentation: {
            providerFailure: {
              summary: "The selected model is currently unavailable.",
              detail: "model not found",
              context: { status_code: 404, provider_code: "model_not_found" },
            },
          },
        })}
      />,
    );

    expect(screen.getByTestId("chat-provider-failure")).toHaveTextContent("model not found");
    expect(screen.getByTestId("chat-provider-failure")).toHaveTextContent("status_code");
  });

  it("does not render a chat failure banner", () => {
    const props = Object.assign(createProps(), { errorBannerMessage: "Failed to send message." });

    render(<ChatMessageListSection {...props} />);

    expect(screen.queryByText("Failed to send message.")).not.toBeInTheDocument();
  });

  it("overlays a scoped indicator over the message area during a session switch without unmounting the VList", () => {
    render(<ChatMessageListSection {...createProps({ switchIndicator: { label: "Loading session..." } })} />);

    expect(screen.getByTestId("message-list")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Loading session...");
  });

  it("shows the opaque safety board without text when the switch has not yet warranted the loading label", () => {
    render(<ChatMessageListSection {...createProps({ switchIndicator: {} })} />);

    expect(screen.getByTestId("message-list")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("");
  });
});
