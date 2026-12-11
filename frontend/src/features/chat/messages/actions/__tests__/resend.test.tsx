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

describe("MessageActionBar - Resend button", () => {
  it("should render resend button for user messages when onResend is provided", () => {
    const onResend = vi.fn();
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
        onResend={onResend}
      />,
    );

    expect(screen.getByLabelText("chat.actions.resend")).toBeInTheDocument();
  });

  it("should not render resend button for assistant messages", () => {
    const onResend = vi.fn();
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
        onResend={onResend}
      />,
    );

    expect(screen.queryByLabelText("chat.actions.resend")).not.toBeInTheDocument();
  });

  it("should call onResend when clicked", async () => {
    const user = userEvent.setup();
    const onResend = vi.fn();
    const message = createMockMessage({ id: buildMessageId("msg-1"), role: "user" });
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
        onResend={onResend}
      />,
    );

    await user.click(screen.getByLabelText("chat.actions.resend"));

    expect(onResend).toHaveBeenCalledWith(buildMessageId("msg-1"));
  });

  it("should show loading state when resending", () => {
    const onResend = vi.fn();
    const message = createMockMessage({ id: buildMessageId("msg-1"), role: "user" });
    const chatTree = createMockChatTree();

    render(
      <MessageActionBar
        message={message}
        chatTree={chatTree}
        isLoading={false}
        streamingMessageId={null}
        regeneratingMessageId={null}
        resendingMessageId={buildMessageId("msg-1")}
        onCopy={vi.fn()}
        onResend={onResend}
      />,
    );

    expect(screen.getByLabelText("chat.actions.resending")).toBeInTheDocument();
    expect(screen.getByLabelText("chat.actions.resending")).toBeDisabled();
  });
});
