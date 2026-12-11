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

describe("MessageActionBar - Continue button", () => {
  it("should render continue button for assistant messages when onContinue is provided", () => {
    const onContinue = vi.fn();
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
        onRegenerate={vi.fn()}
        onContinue={onContinue}
      />,
    );

    expect(screen.getByLabelText("chat.actions.continue")).toBeInTheDocument();
  });

  it("should not render continue button without onRegenerate handler", () => {
    const onContinue = vi.fn();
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
        onContinue={onContinue}
      />,
    );

    expect(screen.queryByLabelText("chat.actions.continue")).not.toBeInTheDocument();
  });

  it("should call onContinue when clicked", async () => {
    const user = userEvent.setup();
    const onContinue = vi.fn();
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
        onRegenerate={vi.fn()}
        onContinue={onContinue}
      />,
    );

    await user.click(screen.getByLabelText("chat.actions.continue"));

    expect(onContinue).toHaveBeenCalledWith({
      messageId: buildMessageId("msg-1"),
      signal: expect.any(AbortSignal),
    });
  });
});
