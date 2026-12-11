import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { buildPartId, buildTextAttachmentFilename } from "@/test/utils/semantic-type-builders";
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

describe("MessageActionBar - Copy button", () => {
  it("should render copy button for all messages", () => {
    const onCopy = vi.fn();
    const message = createMockMessage();
    const chatTree = createMockChatTree();

    render(
      <MessageActionBar
        message={message}
        chatTree={chatTree}
        isLoading={false}
        streamingMessageId={null}
        regeneratingMessageId={null}
        resendingMessageId={null}
        onCopy={onCopy}
      />,
    );

    expect(screen.getByLabelText("chat.actions.copy")).toBeInTheDocument();
  });

  it("should call onCopy with message content when clicked", async () => {
    const user = userEvent.setup();
    const onCopy = vi.fn().mockResolvedValue(undefined);
    const message = createMockMessage({
      parts: [{ type: "text", text: "Copy this text" }],
    });
    const chatTree = createMockChatTree();

    render(
      <MessageActionBar
        message={message}
        chatTree={chatTree}
        isLoading={false}
        streamingMessageId={null}
        regeneratingMessageId={null}
        resendingMessageId={null}
        onCopy={onCopy}
      />,
    );

    await user.click(screen.getByLabelText("chat.actions.copy"));

    await waitFor(() => {
      expect(onCopy).toHaveBeenCalledWith("Copy this text");
    });
  });

  it("should copy text built from parts, not the search-index text_content", async () => {
    // Reproduces Bug 2: text_content may carry attachment text joined in by the backend's
    // search-index derivation. Copy must use the display text derived from parts instead.
    const user = userEvent.setup();
    const onCopy = vi.fn().mockResolvedValue(undefined);
    const message = createMockMessage({
      parts: [
        { type: "text", text: "Copy this text" },
        {
          id: buildPartId("part-attachment-1"),
          type: "text_attachment",
          filename: buildTextAttachmentFilename("notes.md"),
          text: "attached file body",
        },
      ],
    });
    const chatTree = createMockChatTree();

    render(
      <MessageActionBar
        message={message}
        chatTree={chatTree}
        isLoading={false}
        streamingMessageId={null}
        regeneratingMessageId={null}
        resendingMessageId={null}
        onCopy={onCopy}
      />,
    );

    await user.click(screen.getByLabelText("chat.actions.copy"));

    await waitFor(() => {
      expect(onCopy).toHaveBeenCalledWith("Copy this text");
    });
  });
});
