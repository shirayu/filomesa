import { act, render, screen } from "@testing-library/react";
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

describe("MessageActionBar - Disabled states", () => {
  it("should disable action buttons when isLoading is true", async () => {
    const message = createMockMessage({ role: "assistant" });
    const chatTree = createMockChatTree();

    await act(async () => {
      render(
        <MessageActionBar
          message={message}
          chatTree={chatTree}
          isLoading={true}
          streamingMessageId={null}
          regeneratingMessageId={null}
          resendingMessageId={null}
          onCopy={vi.fn()}
          onRegenerate={vi.fn()}
          onContinue={vi.fn()}
          onDelete={vi.fn()}
        />,
      );
    });

    expect(screen.getByLabelText("chat.actions.regenerate")).toBeDisabled();
    expect(screen.getByLabelText("chat.actions.continue")).toBeDisabled();
    expect(screen.getByLabelText("common.labels.actions")).toBeDisabled();
  });

  it("should disable action buttons when message is streaming", async () => {
    const message = createMockMessage({ id: buildMessageId("msg-1"), role: "assistant", isStreaming: true });
    const chatTree = createMockChatTree();

    await act(async () => {
      render(
        <MessageActionBar
          message={message}
          chatTree={chatTree}
          isLoading={false}
          streamingMessageId={buildMessageId("msg-1")}
          regeneratingMessageId={null}
          resendingMessageId={null}
          onCopy={vi.fn()}
          onRegenerate={vi.fn()}
          onContinue={vi.fn()}
          onDelete={vi.fn()}
        />,
      );
    });

    expect(screen.getByLabelText("chat.actions.regenerate")).toBeDisabled();
    expect(screen.getByLabelText("chat.actions.continue")).toBeDisabled();
    expect(screen.getByLabelText("common.labels.actions")).toBeDisabled();
  });

  it("disables persisted actions with a reason while keeping Copy available", () => {
    const message = createMockMessage({ role: "assistant" });

    render(
      <MessageActionBar
        message={message}
        chatTree={createMockChatTree()}
        isLoading={false}
        streamingMessageId={null}
        regeneratingMessageId={null}
        resendingMessageId={null}
        persistedMutationUnavailableReason="chat.remoteChange.canonicalUpdateRequired"
        onCopy={vi.fn()}
        onRegenerate={vi.fn()}
        onContinue={vi.fn()}
        onDelete={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("chat.actions.regenerate")).toBeDisabled();
    expect(screen.getByLabelText("chat.actions.regenerate")).toHaveAttribute(
      "title",
      "chat.remoteChange.canonicalUpdateRequired",
    );
    expect(screen.getByLabelText("chat.actions.continue")).toBeDisabled();
    expect(screen.getByLabelText("common.labels.actions")).toBeDisabled();
    expect(screen.getByLabelText("chat.actions.copy")).toBeEnabled();
  });
});
