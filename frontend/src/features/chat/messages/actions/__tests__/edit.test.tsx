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

describe("MessageActionBar - Edit menu item", () => {
  it("renders the edit menu item whenever onEdit is provided", async () => {
    const user = userEvent.setup();
    const onEdit = vi.fn();

    render(
      <MessageActionBar
        message={createMockMessage({ id: buildMessageId("msg-1") })}
        chatTree={createMockChatTree()}
        isLoading={false}
        streamingMessageId={null}
        regeneratingMessageId={null}
        resendingMessageId={null}
        onCopy={vi.fn()}
        onEdit={onEdit}
      />,
    );

    await user.click(screen.getByLabelText("common.labels.actions"));
    await user.click(screen.getByText("chat.actions.edit"));

    expect(onEdit).toHaveBeenCalledOnce();
  });
});
