import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import { OutlinePanel } from "./OutlinePanel";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) => {
      if (key === "chat.parameters.outline.empty") return "No messages yet.";
      if (key === "chat.parameters.outline.branchPoint") return `${options?.count} branches at this point`;
      if (key === "chat.parameters.outline.rowLabel") return `Jump to message #${options?.position}`;
      return key;
    },
  }),
}));

const buildTreeWithBranch = () =>
  new ChatTreeBuilder()
    .addRoot({ id: "m1", role: "user", text: "Hello there" })
    .addChild("m1", { id: "a1", role: "assistant", text: "Hi, how can I help?" })
    .addChild("a1", { id: "m2", role: "user", text: "Original question" })
    .addChild("m2", { id: "a2", role: "assistant", text: "Original answer" })
    .addChild("a1", { id: "edited-m2", role: "user", text: "Edited question" })
    .addChild("edited-m2", { id: "edited-a2", role: "assistant", text: "Edited answer" })
    .build();

const messagesFromTree = (tree: ReturnType<typeof buildTreeWithBranch>, leafId: string) => {
  const nodes: Array<{ message: (typeof tree.nodeMap extends Map<string, infer V> ? V : never)["message"] }> = [];
  let current = tree.nodeMap.get(testMessageId(leafId));
  while (current) {
    nodes.push({ message: current.message });
    const parentId = current.message.parent_chat_message_id;
    current = parentId ? tree.nodeMap.get(parentId) : undefined;
  }
  return nodes.reverse().map((n) => n.message);
};

describe("OutlinePanel", () => {
  it("renders an empty state when there are no active branch messages", () => {
    const tree = new ChatTreeBuilder().build();
    render(<OutlinePanel messages={[]} chatTree={tree} activeMessageId={null} onJumpToMessage={vi.fn()} />);

    expect(screen.getByText("No messages yet.")).toBeInTheDocument();
  });

  it("renders only the active branch rows, numbered by the shared position helper, and skips non-active siblings", () => {
    const tree = buildTreeWithBranch();
    const activeMessages = messagesFromTree(tree, "edited-a2");

    render(
      <OutlinePanel
        messages={activeMessages}
        chatTree={tree}
        activeMessageId={testMessageId("edited-a2")}
        onJumpToMessage={vi.fn()}
      />,
    );

    const rows = screen.getAllByRole("button");
    expect(rows).toHaveLength(4);
    expect(rows[0]).toHaveAccessibleName("Jump to message #1");
    expect(rows[2]).toHaveAccessibleName("Jump to message #3");
    expect(screen.queryByText("Original question")).not.toBeInTheDocument();
    expect(screen.queryByText("Original answer")).not.toBeInTheDocument();
    expect(screen.getByText("Edited question")).toBeInTheDocument();
    expect(screen.getByText("Edited answer")).toBeInTheDocument();
  });

  it("marks the branch point with the sibling count", () => {
    const tree = buildTreeWithBranch();
    const activeMessages = messagesFromTree(tree, "edited-a2");

    render(
      <OutlinePanel
        messages={activeMessages}
        chatTree={tree}
        activeMessageId={testMessageId("edited-a2")}
        onJumpToMessage={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("2 branches at this point")).toBeInTheDocument();
  });

  it("calls onJumpToMessage with the row's messageId when clicked", async () => {
    const user = userEvent.setup();
    const tree = buildTreeWithBranch();
    const activeMessages = messagesFromTree(tree, "edited-a2");
    const onJumpToMessage = vi.fn();

    render(
      <OutlinePanel
        messages={activeMessages}
        chatTree={tree}
        activeMessageId={testMessageId("edited-a2")}
        onJumpToMessage={onJumpToMessage}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Jump to message #3" }));
    expect(onJumpToMessage).toHaveBeenCalledWith(testMessageId("edited-m2"));
  });

  it("falls back to the latest-leaf branch when activeMessageId is null but the tree is non-empty", () => {
    const tree = buildTreeWithBranch();
    const activeMessages = messagesFromTree(tree, "edited-a2");

    render(<OutlinePanel messages={activeMessages} chatTree={tree} activeMessageId={null} onJumpToMessage={vi.fn()} />);

    const rows = screen.getAllByRole("button");
    expect(rows).toHaveLength(4);
    expect(screen.getByText("Edited question")).toBeInTheDocument();
    expect(screen.getByText("Edited answer")).toBeInTheDocument();
    expect(screen.queryByText("Original question")).not.toBeInTheDocument();
  });

  it("updates rows after switching to a different branch", () => {
    const tree = buildTreeWithBranch();
    const plainActiveMessages = messagesFromTree(tree, "a2");

    const { rerender } = render(
      <OutlinePanel
        messages={plainActiveMessages}
        chatTree={tree}
        activeMessageId={testMessageId("a2")}
        onJumpToMessage={vi.fn()}
      />,
    );
    expect(screen.getByText("Original question")).toBeInTheDocument();
    expect(screen.queryByText("Edited question")).not.toBeInTheDocument();

    const editedActiveMessages = messagesFromTree(tree, "edited-a2");
    rerender(
      <OutlinePanel
        messages={editedActiveMessages}
        chatTree={tree}
        activeMessageId={testMessageId("edited-a2")}
        onJumpToMessage={vi.fn()}
      />,
    );
    expect(screen.queryByText("Original question")).not.toBeInTheDocument();
    expect(screen.getByText("Edited question")).toBeInTheDocument();
  });
});
