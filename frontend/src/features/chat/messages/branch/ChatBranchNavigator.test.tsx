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

describe("ChatBranchNavigator", () => {
  beforeEach(() => {
    resetMessageIndex();
    mockUseMediaQuery.mockReturnValue(true);
  });

  it("disables the trigger and never opens the popover when there is no content", async () => {
    const user = userEvent.setup();
    const root = createMessage({ id: buildMessageId("root"), text_content: "Root" });
    const child = createMessage({
      id: buildMessageId("child"),
      text_content: "Child",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-02T00:00:00Z",
    });
    const tree = buildTree(root, child);

    render(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("child")}
        onSelectNode={vi.fn()}
        hasContent={false}
      />,
    );

    const trigger = screen.getByRole("button");
    expect(trigger).toBeDisabled();
    await user.click(trigger);
    expect(screen.queryByTestId("chat-branch-navigator-popover")).not.toBeInTheDocument();
  });

  it("should render sibling options and call onSelectNode with latest descendant: stream-terminal-sibling-count-reload-parity", async () => {
    const user = userEvent.setup();
    const root = createMessage({
      id: buildMessageId("root"),
      text_content: "Root message",
      created_at: "2024-01-01T00:00:00Z",
    });
    const branchA = createMessage({
      id: buildMessageId("branch-a"),
      role: "user",
      parts: [{ type: "text", text: "Branch A" }],
      text_content: "Branch A",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-02T00:00:00Z",
    });
    const branchB = createMessage({
      id: buildMessageId("branch-b"),
      role: "assistant",
      parts: [{ type: "text", text: "Branch B" }],
      text_content: "Branch B",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-03T00:00:00Z",
    });
    const branchBLeaf = createMessage({
      id: buildMessageId("branch-b-leaf"),
      role: "assistant",
      parts: [{ type: "text", text: "Branch B Leaf" }],
      text_content: "Branch B Leaf",
      parent_chat_message_id: buildMessageId("branch-b"),
      created_at: "2024-01-04T00:00:00Z",
    });
    const tree = buildTree(root, branchA, branchB, branchBLeaf);
    const handleSelect = vi.fn();

    render(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("branch-a")}
        onSelectNode={handleSelect}
        hasContent={true}
      />,
    );

    expect(screen.queryByText("Branch A")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "chat.branchNavigator.show" }));

    expect(screen.getByTestId("chat-branch-navigator-popover")).toBeInTheDocument();
    expect(screen.getByText("chat.messageNavigation.branch")).toBeInTheDocument();
    const branchAOption = screen.getByRole("button", { name: /Branch A/ });
    const branchBOption = screen.getByRole("button", { name: /Branch B/ });
    expect(branchAOption).toBeInTheDocument();
    expect(branchBOption).toBeInTheDocument();
    // role-based styling class from getChatRoleStyle("user") vs ("assistant")
    expect(branchAOption.className).toContain("sky");
    expect(branchBOption.className).toContain("amber");

    await user.click(branchBOption);

    expect(handleSelect).toHaveBeenCalledTimes(1);
    expect(handleSelect).toHaveBeenCalledWith(buildMessageId("branch-b-leaf"));
  });

  it("separates branch levels with a level label instead of color", async () => {
    const user = userEvent.setup();
    const root = createMessage({
      id: buildMessageId("root"),
      text_content: "Root",
      created_at: "2024-01-01T00:00:00Z",
    });
    const branchA1 = createMessage({
      id: buildMessageId("branch-a1"),
      parts: [{ type: "text", text: "Branch A1" }],
      text_content: "Branch A1",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-02T00:00:00Z",
    });
    const branchA2 = createMessage({
      id: buildMessageId("branch-a2"),
      parts: [{ type: "text", text: "Branch A2" }],
      text_content: "Branch A2",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-03T00:00:00Z",
    });
    const branchB1 = createMessage({
      id: buildMessageId("branch-b1"),
      parts: [{ type: "text", text: "Branch B1" }],
      text_content: "Branch B1",
      parent_chat_message_id: buildMessageId("branch-a1"),
      created_at: "2024-01-04T00:00:00Z",
    });
    const branchB2 = createMessage({
      id: buildMessageId("branch-b2"),
      parts: [{ type: "text", text: "Branch B2" }],
      text_content: "Branch B2",
      parent_chat_message_id: buildMessageId("branch-a1"),
      created_at: "2024-01-05T00:00:00Z",
    });
    const tree = buildTree(root, branchA1, branchA2, branchB1, branchB2);
    const handleSelect = vi.fn();

    render(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("branch-b1")}
        onSelectNode={handleSelect}
        hasContent={true}
      />,
    );

    await user.click(screen.getByRole("button", { name: "chat.branchNavigator.show" }));

    expect(screen.getByText("chat.branchNavigator.levelLabel:1")).toBeInTheDocument();
    expect(screen.getByText("chat.branchNavigator.levelLabel:2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Branch A1/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Branch A2/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Branch B1/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Branch B2/ })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Branch A2/ }));
    expect(handleSelect).toHaveBeenCalledWith(buildMessageId("branch-a2"));
  });

  it("closes the popover once hasContent becomes false while open", async () => {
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
      />,
    );

    await user.click(screen.getByRole("button", { name: "chat.branchNavigator.show" }));
    expect(screen.getByTestId("chat-branch-navigator-popover")).toBeInTheDocument();

    rerender(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("branch-a")}
        onSelectNode={vi.fn()}
        hasContent={false}
      />,
    );

    expect(screen.queryByTestId("chat-branch-navigator-popover")).not.toBeInTheDocument();
  });

  it("truncates long content in preview", async () => {
    const user = userEvent.setup();
    const root = createMessage({
      id: buildMessageId("root"),
      text_content: "Root",
      created_at: "2024-01-01T00:00:00Z",
    });
    const longContent = "A".repeat(50);
    const branchA = createMessage({
      id: buildMessageId("branch-a"),
      text_content: longContent,
      parts: [{ type: "text", text: longContent }],
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-02T00:00:00Z",
    });
    const branchB = createMessage({
      id: buildMessageId("branch-b"),
      parts: [{ type: "text", text: "Short" }],
      text_content: "Short",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-03T00:00:00Z",
    });
    const tree = buildTree(root, branchA, branchB);

    render(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("branch-a")}
        onSelectNode={vi.fn()}
        hasContent={true}
      />,
    );

    await user.click(screen.getByRole("button", { name: "chat.branchNavigator.show" }));

    const expectedPreview = `${"A".repeat(32)}…`;
    expect(screen.getByText(expectedPreview)).toBeInTheDocument();
  });

  it("displays the empty content label for empty messages", async () => {
    const user = userEvent.setup();
    const root = createMessage({
      id: buildMessageId("root"),
      text_content: "Root",
      created_at: "2024-01-01T00:00:00Z",
    });
    const branchA = createMessage({
      id: buildMessageId("branch-a"),
      parts: [{ type: "text", text: "" }],
      text_content: "",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-02T00:00:00Z",
    });
    const branchB = createMessage({
      id: buildMessageId("branch-b"),
      parts: [{ type: "text", text: "Not empty" }],
      text_content: "Not empty",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-03T00:00:00Z",
    });
    const tree = buildTree(root, branchA, branchB);

    render(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("branch-a")}
        onSelectNode={vi.fn()}
        hasContent={true}
      />,
    );

    await user.click(screen.getByRole("button", { name: "chat.branchNavigator.show" }));

    expect(screen.getByText("chat.branchNavigator.emptyContent")).toBeInTheDocument();
  });

  it("renders nothing below the desktop breakpoint", () => {
    mockUseMediaQuery.mockReturnValue(false);
    const root = createMessage({
      id: buildMessageId("root"),
      text_content: "Root",
      created_at: "2024-01-01T00:00:00Z",
    });
    const branchA = createMessage({
      id: buildMessageId("branch-a"),
      text_content: "Branch A",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-02T00:00:00Z",
    });
    const branchB = createMessage({
      id: buildMessageId("branch-b"),
      text_content: "Branch B",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-03T00:00:00Z",
    });
    const tree = buildTree(root, branchA, branchB);

    const { container } = render(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("branch-a")}
        onSelectNode={vi.fn()}
        hasContent={true}
      />,
    );

    expect(container).toBeEmptyDOMElement();
  });

  it("exposes aria-haspopup and aria-label on the trigger and popover content", async () => {
    const user = userEvent.setup();
    const root = createMessage({
      id: buildMessageId("root"),
      text_content: "Root",
      created_at: "2024-01-01T00:00:00Z",
    });
    const branchA = createMessage({
      id: buildMessageId("branch-a"),
      text_content: "Branch A",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-02T00:00:00Z",
    });
    const branchB = createMessage({
      id: buildMessageId("branch-b"),
      text_content: "Branch B",
      parent_chat_message_id: buildMessageId("root"),
      created_at: "2024-01-03T00:00:00Z",
    });
    const tree = buildTree(root, branchA, branchB);

    render(
      <ChatBranchNavigator
        tree={tree}
        activeMessageId={buildMessageId("branch-a")}
        onSelectNode={vi.fn()}
        hasContent={true}
      />,
    );

    const trigger = screen.getByRole("button", { name: "chat.branchNavigator.show" });
    expect(trigger).toHaveAttribute("aria-haspopup", "dialog");

    await user.click(trigger);

    const popover = screen.getByTestId("chat-branch-navigator-popover");
    expect(popover).toHaveAttribute("aria-label", "chat.messageNavigation.branch");
  });
});
