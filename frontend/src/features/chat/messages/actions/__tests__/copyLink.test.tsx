import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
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

const { handleSuccessMock, handleErrorMock, copyToClipboardMock } = vi.hoisted(() => ({
  handleSuccessMock: vi.fn(),
  handleErrorMock: vi.fn(),
  copyToClipboardMock: vi.fn(),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleSuccess: handleSuccessMock,
    handleError: handleErrorMock,
  }),
}));

vi.mock("@/utils/clipboard", () => ({
  copyToClipboard: copyToClipboardMock,
}));

beforeEach(() => {
  copyToClipboardMock.mockResolvedValue(undefined);
});

function renderAtSession(sessionId: string, children: ReactNode) {
  return render(
    <MemoryRouter initialEntries={[`/chat/${sessionId}`]}>
      <Routes>
        <Route path="/chat/:id" element={children} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("MessageActionBar - Copy link button", () => {
  it("copies the deep link for the message to the clipboard", async () => {
    const user = userEvent.setup();
    const onCopy = vi.fn();
    const message = createMockMessage({ id: buildMessageId("msg-123") });
    const chatTree = createMockChatTree();

    renderAtSession(
      "session-456",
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

    await user.click(screen.getByLabelText("chat.actions.copyLink"));

    await waitFor(() => {
      expect(copyToClipboardMock).toHaveBeenCalledWith(
        expect.stringContaining(`/chat/session-456?messageId=${buildMessageId("msg-123")}`),
      );
    });
    expect(handleSuccessMock).toHaveBeenCalledWith("chat.actions.copyLinkSuccess");
  });

  it("reports an error when the clipboard write fails", async () => {
    copyToClipboardMock.mockRejectedValueOnce(new Error("denied"));
    const user = userEvent.setup();
    const onCopy = vi.fn();
    const message = createMockMessage({ id: buildMessageId("msg-123") });
    const chatTree = createMockChatTree();

    renderAtSession(
      "session-456",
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

    await user.click(screen.getByLabelText("chat.actions.copyLink"));

    await waitFor(() => {
      expect(handleErrorMock).toHaveBeenCalledWith(expect.any(Error), "Failed to copy link");
    });
    expect(handleSuccessMock).not.toHaveBeenCalled();
  });

  it("does not render when the message has no id", () => {
    const onCopy = vi.fn();
    const message = createMockMessage({ id: createInvalidPayload<Message["id"]>(null) });
    const chatTree = createMockChatTree();

    renderAtSession(
      "session-456",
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

    expect(screen.queryByLabelText("chat.actions.copyLink")).not.toBeInTheDocument();
  });
});
