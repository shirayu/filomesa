import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import {
  createMockChatTree,
  createMockMessage,
  mockDeleteDialog,
  mockDropdownMenu,
  mockReactI18next,
} from "../../__tests__/fixtures";
import { TestMessageActionBar as MessageActionBar } from "./MessageActionBar.test-utils";

mockReactI18next();
mockDropdownMenu();
mockDeleteDialog();

describe("MessageActionBar - Regenerate button", () => {
  it("should render regenerate button for assistant messages when onRegenerate is provided", () => {
    const onRegenerate = vi.fn();
    const message = createMockMessage({ role: "assistant" });
    const chatTree = createMockChatTree();

    render(
      <MessageActionBar
        message={message}
        chatTree={chatTree}
        isLoading={false}
        streamingMessageId={null}
        regeneratingMessageId={null}
        resendingMessageId={null}
        onCopy={vi.fn()}
        onRegenerate={onRegenerate}
      />,
    );

    expect(screen.getByLabelText("chat.actions.regenerate")).toBeInTheDocument();
  });

  it("should not render regenerate button for user messages", () => {
    const onRegenerate = vi.fn();
    const message = createMockMessage({ role: "user" });
    const chatTree = createMockChatTree();

    render(
      <MessageActionBar
        message={message}
        chatTree={chatTree}
        isLoading={false}
        streamingMessageId={null}
        regeneratingMessageId={null}
        resendingMessageId={null}
        onCopy={vi.fn()}
        onRegenerate={onRegenerate}
      />,
    );

    expect(screen.queryByLabelText("chat.actions.regenerate")).not.toBeInTheDocument();
  });

  it("should call onRegenerate when clicked", async () => {
    const user = userEvent.setup();
    const onRegenerate = vi.fn();
    const message = createMockMessage({ id: buildMessageId("msg-1"), role: "assistant" });
    const chatTree = createMockChatTree();

    render(
      <MessageActionBar
        message={message}
        chatTree={chatTree}
        isLoading={false}
        streamingMessageId={null}
        regeneratingMessageId={null}
        resendingMessageId={null}
        onCopy={vi.fn()}
        onRegenerate={onRegenerate}
      />,
    );

    await user.click(screen.getByLabelText("chat.actions.regenerate"));

    expect(onRegenerate).toHaveBeenCalledWith(buildMessageId("msg-1"));
  });

  it("should show loading state when regenerating", () => {
    const onRegenerate = vi.fn();
    const message = createMockMessage({ id: buildMessageId("msg-1"), role: "assistant" });
    const chatTree = createMockChatTree();

    render(
      <MessageActionBar
        message={message}
        chatTree={chatTree}
        isLoading={false}
        streamingMessageId={null}
        regeneratingMessageId={buildMessageId("msg-1")}
        resendingMessageId={null}
        onCopy={vi.fn()}
        onRegenerate={onRegenerate}
      />,
    );

    expect(screen.getByLabelText("chat.actions.regenerating")).toBeInTheDocument();
    expect(screen.getByLabelText("chat.actions.regenerating")).toBeDisabled();
  });
});
