import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Suspense } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { testMessageId } from "@/features/chat/test-utils";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageActionCommands } from "./MessageActionCommands.types";
import { MessageActionMenu } from "./MessageActionMenu";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

const mockDeleteMessageDialog = vi.fn();
vi.mock("@/features/chat/components/DeleteMessageDialog", () => ({
  DeleteMessageDialog: (props: { open: boolean; onConfirm: () => void; onOpenChange: (open: boolean) => void }) => {
    mockDeleteMessageDialog(props);
    if (!props.open) return null;
    return (
      <div data-testid="delete-dialog">
        <button type="button" onClick={props.onConfirm}>
          confirm
        </button>
        <button type="button" onClick={() => props.onOpenChange(false)}>
          cancel
        </button>
      </div>
    );
  },
}));

vi.mock("@/features/chat/messages/tree", () => ({
  getSiblingNodes: vi.fn((tree: ChatTree, id: ReturnType<typeof testMessageId> | null) => {
    if (!id) return [];
    const node = tree.nodeMap.get(id);
    if (!node) return [];
    return tree.nodeMap.size > 1 ? [node, { message: { id: buildMessageId("sibling") }, children: [] }] : [node];
  }),
}));

const makeMessage = (id: string): Message => ({
  id: testMessageId(id),
  role: "user",
  parts: [],
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2024-01-01T00:00:00Z",
});

const makeSingleNodeTree = (id: string): ChatTree => {
  const messageId = testMessageId(id);
  const node = { message: makeMessage(id), children: [] };
  return { roots: [node], nodeMap: new Map([[messageId, node]]) };
};

const makeMultiNodeTree = (id: string): ChatTree => {
  const messageId = testMessageId(id);
  const siblingId = testMessageId("sibling");
  const node = { message: makeMessage(id), children: [] };
  const sibling = { message: makeMessage("sibling"), children: [] };
  return {
    roots: [node, sibling],
    nodeMap: new Map([
      [messageId, node],
      [siblingId, sibling],
    ]),
  };
};

const messageActions = (actions: Partial<MessageActionCommands> = {}): MessageActionCommands => ({
  onCopyMessage: vi.fn().mockResolvedValue(undefined),
  ...actions,
});

describe("MessageActionMenu", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns null when no onDelete and no onDeleteWithSiblings", () => {
    const { container } = render(
      <MessageActionMenu
        context={{ message: makeMessage("m1"), chatTree: makeSingleNodeTree("m1") }}
        availability={{ isDisabled: false }}
      />,
    );
    expect(container.firstChild).toBeNull();
  });

  it("returns null when message has no id", () => {
    const msgNoId = createInvalidPayload<Message>({ ...makeMessage("m1"), id: undefined });
    const { container } = render(
      <MessageActionMenu
        context={{ message: msgNoId, chatTree: makeSingleNodeTree("m1") }}
        availability={{ isDisabled: false }}
        actions={messageActions({ onDeleteMessage: vi.fn() })}
      />,
    );
    expect(container.firstChild).toBeNull();
  });

  it("renders trigger button when onDelete is provided", () => {
    render(
      <MessageActionMenu
        context={{ message: makeMessage("m1"), chatTree: makeSingleNodeTree("m1") }}
        availability={{ isDisabled: false }}
        actions={messageActions({ onDeleteMessage: vi.fn() })}
      />,
    );
    expect(screen.getByRole("button", { name: "common.labels.actions" })).toBeInTheDocument();
  });

  it("renders trigger button when only onEdit is provided", () => {
    render(
      <MessageActionMenu
        context={{ message: makeMessage("m1"), chatTree: makeSingleNodeTree("m1") }}
        availability={{ isDisabled: false }}
        onEdit={vi.fn()}
      />,
    );
    expect(screen.getByRole("button", { name: "common.labels.actions" })).toBeInTheDocument();
  });

  it("trigger button is disabled when isDisabled=true", () => {
    render(
      <MessageActionMenu
        context={{ message: makeMessage("m1"), chatTree: makeSingleNodeTree("m1") }}
        availability={{ isDisabled: true }}
        actions={messageActions({ onDeleteMessage: vi.fn() })}
      />,
    );
    expect(screen.getByRole("button", { name: "common.labels.actions" })).toBeDisabled();
  });

  it("opens dropdown and shows delete branch item on click", async () => {
    const user = userEvent.setup();
    render(
      <MessageActionMenu
        context={{ message: makeMessage("m1"), chatTree: makeSingleNodeTree("m1") }}
        availability={{ isDisabled: false }}
        actions={messageActions({ onDeleteMessage: vi.fn() })}
      />,
    );
    await user.click(screen.getByRole("button", { name: "common.labels.actions" }));
    expect(screen.getByText("chat.actions.deleteBranch")).toBeInTheDocument();
  });

  it("exposes reversible commands from the same overflow trigger", async () => {
    const user = userEvent.setup();
    const onCopyMessage = vi.fn().mockResolvedValue(undefined);
    const onRegenerate = vi.fn().mockResolvedValue(undefined);
    const message = { ...makeMessage("m1"), role: "assistant" as const };
    render(
      <MessageActionMenu
        context={{ message: message, chatTree: makeSingleNodeTree("m1") }}
        availability={{ isDisabled: false }}
        actions={{ onCopyMessage, onRegenerate }}
      />,
    );

    await user.click(screen.getByRole("button", { name: "common.labels.actions" }));
    expect(screen.getByText("chat.actions.copy")).toBeInTheDocument();
    expect(screen.getByText("chat.actions.regenerate")).toBeInTheDocument();

    await user.click(screen.getByText("chat.actions.regenerate"));
    expect(onRegenerate).toHaveBeenCalledWith(testMessageId("m1"));
  });

  it("calls onEdit when edit item is selected", async () => {
    const user = userEvent.setup();
    const onEdit = vi.fn();
    render(
      <MessageActionMenu
        context={{ message: makeMessage("m1"), chatTree: makeSingleNodeTree("m1") }}
        availability={{ isDisabled: false }}
        onEdit={onEdit}
        actions={messageActions({ onDeleteMessage: vi.fn() })}
      />,
    );
    await user.click(screen.getByRole("button", { name: "common.labels.actions" }));
    fireEvent.click(screen.getByText("chat.actions.edit"));
    expect(onEdit).toHaveBeenCalledOnce();
  });

  it("calls onDelete with message id on confirm", async () => {
    const user = userEvent.setup();
    const onDelete = vi.fn().mockResolvedValue(undefined);
    render(
      <Suspense fallback={null}>
        <MessageActionMenu
          context={{ message: makeMessage("m1"), chatTree: makeSingleNodeTree("m1") }}
          availability={{ isDisabled: false }}
          actions={messageActions({ onDeleteMessage: onDelete })}
        />
      </Suspense>,
    );
    await user.click(screen.getByRole("button", { name: "common.labels.actions" }));
    fireEvent.click(screen.getByText("chat.actions.deleteBranch"));
    await waitFor(() => expect(screen.getByTestId("delete-dialog")).toBeInTheDocument());
    fireEvent.click(screen.getByText("confirm"));
    await waitFor(() => expect(onDelete).toHaveBeenCalledWith(testMessageId("m1")));
  });

  it("closes delete dialog on cancel without calling onDelete", async () => {
    const user = userEvent.setup();
    const onDelete = vi.fn();
    render(
      <Suspense fallback={null}>
        <MessageActionMenu
          context={{ message: makeMessage("m1"), chatTree: makeSingleNodeTree("m1") }}
          availability={{ isDisabled: false }}
          actions={messageActions({ onDeleteMessage: onDelete })}
        />
      </Suspense>,
    );
    await user.click(screen.getByRole("button", { name: "common.labels.actions" }));
    fireEvent.click(screen.getByText("chat.actions.deleteBranch"));
    await waitFor(() => expect(screen.getByTestId("delete-dialog")).toBeInTheDocument());
    fireEvent.click(screen.getByText("cancel"));
    await waitFor(() => expect(screen.queryByTestId("delete-dialog")).not.toBeInTheDocument());
    expect(onDelete).not.toHaveBeenCalled();
  });

  it("delete-all-branches item is disabled when message has no siblings", async () => {
    const user = userEvent.setup();
    render(
      <MessageActionMenu
        context={{ message: makeMessage("m1"), chatTree: makeSingleNodeTree("m1") }}
        availability={{ isDisabled: false }}
        actions={messageActions({ onDeleteMessageWithSiblings: vi.fn() })}
      />,
    );
    await user.click(screen.getByRole("button", { name: "common.labels.actions" }));
    const item = screen.getByText("chat.actions.deleteAllBranches").closest("[data-disabled]");
    expect(item).toBeInTheDocument();
  });

  it("calls onDeleteWithSiblings when all-branches is confirmed", async () => {
    const user = userEvent.setup();
    const onDeleteWithSiblings = vi.fn().mockResolvedValue(undefined);
    render(
      <Suspense fallback={null}>
        <MessageActionMenu
          context={{ message: makeMessage("m1"), chatTree: makeMultiNodeTree("m1") }}
          availability={{ isDisabled: false }}
          actions={messageActions({ onDeleteMessageWithSiblings: onDeleteWithSiblings })}
        />
      </Suspense>,
    );
    await user.click(screen.getByRole("button", { name: "common.labels.actions" }));
    fireEvent.click(screen.getByText("chat.actions.deleteAllBranches"));
    await waitFor(() => expect(screen.getByTestId("delete-dialog")).toBeInTheDocument());
    fireEvent.click(screen.getByText("confirm"));
    await waitFor(() => expect(onDeleteWithSiblings).toHaveBeenCalledWith(testMessageId("m1")));
  });
});
