import { render, renderHook, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { useChatMessageListProps } from "@/features/chat/components/pageSections/props/useChatMessageListProps";
import { createChatPageStateFixture } from "@/features/chat/facade/__tests__/chatPageStateFixture";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";

// Mock react-i18next
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

// Mock virtua VList — jsdom has no layout engine so VList renders nothing.
vi.mock("virtua", () => ({
  VList: ({ children, data, ...props }: React.PropsWithChildren<{ className?: string; data?: unknown }>) => (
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
  ),
}));

import { MessageList } from "../display/MessageList";
import { buildChatTreeFromMessages } from "../tree";
import { createProps, createTestMessage } from "./MessageList.test-setup";

beforeAll(() => {
  Object.defineProperty(window.HTMLElement.prototype, "scrollIntoView", {
    configurable: true,
    value: vi.fn(),
  });
});

describe("MessageList - Editing", () => {
  it("opens the inline editor from a persisted chat page's message-list props", async () => {
    const message = createTestMessage({
      id: buildMessageId("page-edit-message"),
      role: "user",
      text: "Edit this message",
    });
    const state = createChatPageStateFixture();
    state.chat.data.messages = [message];
    state.chat.data.allMessages = [message];
    state.chat.data.chatTree = buildChatTreeFromMessages([message]);
    state.chat.data.activeMessageId = message.id;
    state.session.currentSessionId = buildSessionId("page-edit-session");
    const handlers = {
      handleRegenerateMessage: vi.fn(),
      handleContinueMessage: vi.fn(),
      handleEditMessage: vi.fn(),
      handleResendUserMessage: vi.fn(),
      handleDeleteMessage: vi.fn(),
      handleDeleteMessageWithSiblings: vi.fn(),
    };
    const { result } = renderHook(() => useChatMessageListProps({ state, handlers, copyMessageContent: vi.fn() }));
    const user = userEvent.setup();

    render(<MessageList {...result.current} />);

    await user.click(screen.getByText("Edit this message"));

    expect(await screen.findByRole("textbox", { name: "chat.actions.edit" })).toHaveValue("Edit this message");
  });

  it("should prevent multiple simultaneous edits", async () => {
    const user = userEvent.setup();
    const message1 = createTestMessage({
      id: "message-1",
      role: "user",
      parts: [{ type: "text", text: "First message" }],
    });
    const message2 = createTestMessage({
      id: "message-2",
      role: "user",
      parts: [{ type: "text", text: "Second message" }],
    });

    render(<MessageList {...createProps([message1, message2])} />);

    const editButtons = screen.getAllByRole("button", { name: "chat.actions.edit" });
    await user.click(editButtons[0]);
    const firstTextbox = await screen.findByRole("textbox", { name: "chat.actions.edit" });

    // Verify the first message is being edited
    expect(firstTextbox).toHaveValue("First message");

    // No other message should expose the edit interaction while editing is in progress
    expect(screen.queryAllByRole("button", { name: "chat.actions.edit" })).toHaveLength(0);
  });

  it("should cleanup edit mode when message is removed", async () => {
    const message = createTestMessage({
      id: "user-message",
      role: "user",
      parts: [{ type: "text", text: "Content" }],
    });

    const user = userEvent.setup();
    const { rerender } = render(<MessageList {...createProps([message])} />);

    // Start editing
    const editButton = screen.getByRole("button", { name: "chat.actions.edit" });
    await user.click(editButton);

    // Message is removed
    rerender(<MessageList {...createProps([])} />);

    // Edit UI should be cleaned up
    await waitFor(() => expect(screen.queryByRole("textbox", { name: "chat.actions.edit" })).not.toBeInTheDocument());
  });

  it("reports inline edit draft ownership until the editor closes", async () => {
    const message = createTestMessage({
      id: "edit-evidence",
      role: "user",
      parts: [{ type: "text", text: "Original draft" }],
    });
    const onMessageEditDraftStateChange = vi.fn();
    const user = userEvent.setup();
    render(<MessageList {...createProps([message], { onMessageEditDraftStateChange })} />);

    await user.click(screen.getByRole("button", { name: "chat.actions.edit" }));

    await waitFor(() => expect(onMessageEditDraftStateChange).toHaveBeenLastCalledWith(true));
    expect(screen.getByRole("textbox", { name: "chat.actions.edit" })).toHaveValue("Original draft");

    await user.click(screen.getByRole("button", { name: "common.actions.cancel" }));

    await waitFor(() => expect(onMessageEditDraftStateChange).toHaveBeenLastCalledWith(false));
  });

  it("keeps message editing active when the attachment plus menu is opened", async () => {
    const message = createTestMessage({
      id: "edit-attachment-menu",
      role: "user",
      parts: [{ type: "text", text: "Draft before opening attachments" }],
    });
    const user = userEvent.setup();
    render(<MessageList {...createProps([message])} />);

    await user.click(screen.getByRole("button", { name: "chat.actions.edit" }));
    await screen.findByRole("textbox", { name: "chat.actions.edit" });
    await user.click(screen.getByRole("button", { name: "chat.attachment.addMenu" }));

    expect(await screen.findByRole("button", { name: "chat.attachment.attachFile" })).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.getByRole("textbox", { name: "chat.actions.edit" })).toHaveValue("Draft before opening attachments");
  });
});
