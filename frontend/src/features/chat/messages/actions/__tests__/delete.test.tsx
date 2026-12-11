import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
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

describe("MessageActionBar - Delete menu", () => {
  it("should render overflow menu when onDelete is provided and message has ID", async () => {
    const onDelete = vi.fn();
    const message = createMockMessage({ id: buildMessageId("msg-1") });
    const chatTree = createMockChatTree();

    await act(async () => {
      render(
        <MessageActionBar
          message={message}
          chatTree={chatTree}
          isLoading={false}
          streamingMessageId={null}
          regeneratingMessageId={null}
          resendingMessageId={null}
          onCopy={vi.fn()}
          onDelete={onDelete}
        />,
      );
    });

    expect(screen.getByLabelText("common.labels.actions")).toBeInTheDocument();
  });

  it("should not render menu when message has no ID", () => {
    const onDelete = vi.fn();
    const message = createMockMessage({ id: createInvalidPayload<Message["id"]>(null) });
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
        onDelete={onDelete}
      />,
    );

    expect(screen.queryByLabelText("common.labels.actions")).not.toBeInTheDocument();
  });

  it("should call onDelete with message ID after confirming", async () => {
    const user = userEvent.setup();
    const onDelete = vi.fn();
    const message = createMockMessage({ id: buildMessageId("msg-to-delete") });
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
        onDelete={onDelete}
      />,
    );

    await user.click(screen.getByLabelText("common.labels.actions"));
    await user.click(screen.getByText("chat.actions.deleteBranch"));
    await user.click(screen.getByText("chat.delete.confirm"));

    expect(onDelete).toHaveBeenCalledWith(buildMessageId("msg-to-delete"));
  });

  it("should disable menu trigger when loading", () => {
    const onDelete = vi.fn();
    const message = createMockMessage({ id: buildMessageId("msg-1") });
    const chatTree = createMockChatTree();

    render(
      <MessageActionBar
        message={message}
        chatTree={chatTree}
        isLoading={true}
        streamingMessageId={null}
        regeneratingMessageId={null}
        resendingMessageId={null}
        onCopy={vi.fn()}
        onDelete={onDelete}
      />,
    );

    expect(screen.getByLabelText("common.labels.actions")).toBeDisabled();
  });
});
