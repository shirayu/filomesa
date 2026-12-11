import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import { ChatBranchNavigator } from "./ChatBranchNavigator";
import { buildTree, createMessage, resetMessageIndex } from "./ChatBranchNavigator.test-helpers";

const mockUseMediaQuery = vi.hoisted(() => vi.fn(() => true));

vi.mock("@/hooks/useMediaQuery", () => ({
  useMediaQuery: mockUseMediaQuery,
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) =>
      options?.level !== undefined ? `${key}:${options.level}` : key,
  }),
}));

describe("ChatBranchNavigator live highlight", () => {
  beforeEach(() => {
    resetMessageIndex();
    mockUseMediaQuery.mockReturnValue(true);
  });

  it("highlights the branch candidate matching the currently visible message range", async () => {
    const user = userEvent.setup();
    const root = createMessage({
      id: buildMessageId("root"),
      text_content: "Root",
      created_at: "2024-01-01T00:00:00Z",
    });
    const branchA = createMessage({
      id: buildMessageId("branch-a"),
      parts: [{ type: "text", text: "Branch A" }],
      text_content: "Branch A",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-02T00:00:00Z",
    });
    const branchB = createMessage({
      id: buildMessageId("branch-b"),
      parts: [{ type: "text", text: "Branch B" }],
      text_content: "Branch B",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-03T00:00:00Z",
    });
    const tree = buildTree(root, branchA, branchB);

    const { rerender } = render(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("branch-a")}
        onSelectNode={vi.fn()}
        hasContent={true}
        visibleMessageRange={null}
      />,
    );

    await user.click(screen.getByRole("button", { name: "chat.branchNavigator.show" }));
    expect(screen.queryByTestId("chat-branch-navigator-visible-range-indicator")).not.toBeInTheDocument();

    rerender(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("branch-a")}
        onSelectNode={vi.fn()}
        hasContent={true}
        visibleMessageRange={{
          startMessageId: buildMessageId("root"),
          endMessageId: buildMessageId("branch-a"),
          startCoverage: 1,
          endCoverage: 1,
        }}
      />,
    );

    expect(screen.getByTestId("chat-branch-navigator-visible-range-indicator")).toBeInTheDocument();
    const branchAOption = screen.getByRole("button", { name: /Branch A/ });
    const branchBOption = screen.getByRole("button", { name: /Branch B/ });
    expect(branchAOption.parentElement).toContainElement(
      screen.getByTestId("chat-branch-navigator-visible-range-indicator"),
    );
    expect(branchBOption.parentElement).not.toContainElement(
      screen.queryByTestId("chat-branch-navigator-visible-range-indicator"),
    );
  });

  it("stops tracking the visible range once the popover closes", async () => {
    const user = userEvent.setup();
    const root = createMessage({
      id: buildMessageId("root"),
      text_content: "Root",
      created_at: "2024-01-01T00:00:00Z",
    });
    const branchA = createMessage({
      id: buildMessageId("branch-a"),
      parts: [{ type: "text", text: "Branch A" }],
      text_content: "Branch A",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-02T00:00:00Z",
    });
    const branchB = createMessage({
      id: buildMessageId("branch-b"),
      parts: [{ type: "text", text: "Branch B" }],
      text_content: "Branch B",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-03T00:00:00Z",
    });
    const tree = buildTree(root, branchA, branchB);
    const visibleMessageRange = {
      startMessageId: buildMessageId("root"),
      endMessageId: buildMessageId("branch-a"),
      startCoverage: 1,
      endCoverage: 1,
    };

    const { rerender } = render(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("branch-a")}
        onSelectNode={vi.fn()}
        hasContent={true}
        visibleMessageRange={visibleMessageRange}
      />,
    );

    await user.click(screen.getByRole("button", { name: "chat.branchNavigator.show" }));
    expect(screen.getByTestId("chat-branch-navigator-visible-range-indicator")).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.queryByTestId("chat-branch-navigator-popover")).not.toBeInTheDocument();

    // Simulates the main list no longer reporting a range while the popover is closed
    // (e.g. it unmounted); the closed popover must not have kept tracking it.
    rerender(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("branch-a")}
        onSelectNode={vi.fn()}
        hasContent={true}
        visibleMessageRange={null}
      />,
    );

    await user.click(screen.getByRole("button", { name: "chat.branchNavigator.show" }));
    expect(screen.queryByTestId("chat-branch-navigator-visible-range-indicator")).not.toBeInTheDocument();
  });

  it("notifies the caller when the popover opens and closes", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const root = createMessage({ id: buildMessageId("root"), text_content: "Root" });
    const tree = buildTree(root);

    render(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("root")}
        onSelectNode={vi.fn()}
        hasContent={true}
        onOpenChange={onOpenChange}
      />,
    );

    await user.click(screen.getByRole("button", { name: "chat.branchNavigator.show" }));
    expect(onOpenChange).toHaveBeenLastCalledWith(true);

    await user.keyboard("{Escape}");
    expect(onOpenChange).toHaveBeenLastCalledWith(false);
  });
});
