import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { useRegisterModalActivity } from "@/components/ui/modal-activity";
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

const ActiveModal = () => {
  useRegisterModalActivity();
  return null;
};

describe("MessageActionBar - blocked while a Sheet/Dialog is open (useModalActivity)", () => {
  it("disables regenerate and continue while a modal is active", () => {
    const message = createMockMessage({ id: buildMessageId("msg-1"), role: "assistant" });
    const chatTree = createMockChatTree();

    render(
      <>
        <MessageActionBar
          message={message}
          chatTree={chatTree}
          isLoading={false}
          streamingMessageId={null}
          regeneratingMessageId={null}
          resendingMessageId={null}
          onCopy={vi.fn()}
          onRegenerate={vi.fn()}
          onContinue={vi.fn()}
          onDelete={vi.fn()}
        />
        <ActiveModal />
      </>,
    );

    expect(screen.getByLabelText("chat.actions.regenerate")).toBeDisabled();
    expect(screen.getByLabelText("chat.actions.continue")).toBeDisabled();
  });

  it("does not disable copy while a modal is active (blocking is scoped to generation starters)", () => {
    const message = createMockMessage({ id: buildMessageId("msg-1"), role: "assistant" });
    const chatTree = createMockChatTree();

    render(
      <>
        <MessageActionBar
          message={message}
          chatTree={chatTree}
          isLoading={false}
          streamingMessageId={null}
          regeneratingMessageId={null}
          resendingMessageId={null}
          onCopy={vi.fn()}
          onRegenerate={vi.fn()}
          onContinue={vi.fn()}
          onDelete={vi.fn()}
        />
        <ActiveModal />
      </>,
    );

    expect(screen.getByLabelText("chat.actions.copy")).toBeEnabled();
  });

  it("does not disable resend while a modal is active for user messages", () => {
    const message = createMockMessage({ id: buildMessageId("msg-1"), role: "user" });
    const chatTree = createMockChatTree();

    render(
      <>
        <MessageActionBar
          message={message}
          chatTree={chatTree}
          isLoading={false}
          streamingMessageId={null}
          regeneratingMessageId={null}
          resendingMessageId={null}
          onCopy={vi.fn()}
          onResend={vi.fn()}
          onDelete={vi.fn()}
        />
        <ActiveModal />
      </>,
    );

    expect(screen.getByLabelText("chat.actions.resend")).toBeEnabled();
  });

  it("does not call onRegenerate when clicked while blocked (disabled prevents the click handler)", async () => {
    const user = userEvent.setup();
    const onRegenerate = vi.fn();
    const message = createMockMessage({ id: buildMessageId("msg-1"), role: "assistant" });
    const chatTree = createMockChatTree();

    render(
      <>
        <MessageActionBar
          message={message}
          chatTree={chatTree}
          isLoading={false}
          streamingMessageId={null}
          regeneratingMessageId={null}
          resendingMessageId={null}
          onCopy={vi.fn()}
          onRegenerate={onRegenerate}
        />
        <ActiveModal />
      </>,
    );

    await user.click(screen.getByLabelText("chat.actions.regenerate"));

    expect(onRegenerate).not.toHaveBeenCalled();
  });

  it("re-enables regenerate and continue once no modal is active", () => {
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
        onContinue={vi.fn()}
        onDelete={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("chat.actions.regenerate")).toBeEnabled();
    expect(screen.getByLabelText("chat.actions.continue")).toBeEnabled();
  });
});
