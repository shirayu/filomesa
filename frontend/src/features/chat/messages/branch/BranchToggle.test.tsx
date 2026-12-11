import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import { BranchToggle } from "./BranchToggle";

// Mock the translation hook
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => {
      const translations: Record<string, string> = {
        "chat.roles.user": "User",
        "chat.roles.assistant": "Assistant",
        "chat.roles.system": "System",
        "chat.messageNavigation.branch": "Branch",
        "chat.messageNavigation.selectBranch": "Select Branch",
      };
      return translations[key] || key;
    },
  }),
}));

describe("BranchToggle", () => {
  describe("Single branch (no siblings)", () => {
    it("renders a disabled button when there are no siblings", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Hello" })
        .addChild("msg1", { id: "msg2", role: "assistant", text: "Hi" })
        .build();

      render(<BranchToggle messageId={testMessageId("msg1")} chatTree={tree} onSelectMessage={vi.fn()} />);

      const button = screen.getByRole("button", { name: "Branch" });
      expect(button).toBeDisabled();
    });

    it("renders a disabled button when messageId is null", () => {
      const tree = new ChatTreeBuilder().addRoot({ id: "msg1", role: "user", text: "Hello" }).build();

      render(<BranchToggle messageId={null} chatTree={tree} onSelectMessage={vi.fn()} />);

      const button = screen.getByRole("button", { name: "Branch" });
      expect(button).toBeDisabled();
    });
  });

  describe("Multiple branches (siblings)", () => {
    it("renders an enabled button when there are siblings", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Hello" })
        .addChild("msg1", { id: "msg2", role: "assistant", text: "Response A" })
        .addChild("msg1", { id: "msg3", role: "assistant", text: "Response B" })
        .build();

      render(<BranchToggle messageId={testMessageId("msg2")} chatTree={tree} onSelectMessage={vi.fn()} />);

      const button = screen.getByRole("button", { name: "Branch" });
      expect(button).not.toBeDisabled();
    });

    it("displays all sibling branches in the popover", async () => {
      const user = userEvent.setup();
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Hello" })
        .addChild("msg1", { id: "msg2", role: "assistant", text: "Response A" })
        .addChild("msg1", { id: "msg3", role: "assistant", text: "Response B" })
        .addChild("msg1", { id: "msg4", role: "assistant", text: "Response C" })
        .build();

      render(<BranchToggle messageId={testMessageId("msg2")} chatTree={tree} onSelectMessage={vi.fn()} />);

      const button = screen.getByRole("button", { name: "Branch" });
      await user.click(button);

      expect(screen.getByText("Select Branch")).toBeInTheDocument();
      expect(screen.getByText("Response A")).toBeInTheDocument();
      expect(screen.getByText("Response B")).toBeInTheDocument();
      expect(screen.getByText("Response C")).toBeInTheDocument();
    });

    it("highlights the currently selected branch", async () => {
      const user = userEvent.setup();
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Hello" })
        .addChild("msg1", { id: "msg2", role: "assistant", text: "Response A" })
        .addChild("msg1", { id: "msg3", role: "assistant", text: "Response B" })
        .build();

      render(<BranchToggle messageId={testMessageId("msg2")} chatTree={tree} onSelectMessage={vi.fn()} />);

      const button = screen.getByRole("button", { name: "Branch" });
      await user.click(button);

      const selectedButton = screen.getByRole("button", { name: /Assistant.*Response A/i });
      expect(selectedButton).toBeInTheDocument();
    });

    it("calls onSelectMessage when a branch is clicked", async () => {
      const user = userEvent.setup();
      const onSelectMessage = vi.fn();
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Hello" })
        .addChild("msg1", { id: "msg2", role: "assistant", text: "Response A" })
        .addChild("msg1", { id: "msg3", role: "assistant", text: "Response B" })
        .build();

      render(<BranchToggle messageId={testMessageId("msg2")} chatTree={tree} onSelectMessage={onSelectMessage} />);

      const button = screen.getByRole("button", { name: "Branch" });
      await user.click(button);

      const branchButton = screen.getByRole("button", { name: /Assistant.*Response B/i });
      await user.click(branchButton);

      // selectBranch resolves to the leaf node ID
      expect(onSelectMessage).toHaveBeenCalledWith(testMessageId("msg3"));
    });

    it("truncates long content previews", async () => {
      const user = userEvent.setup();
      const longContent = "A".repeat(50);
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Hello" })
        .addChild("msg1", { id: "msg2", role: "assistant", text: longContent })
        .addChild("msg1", { id: "msg3", role: "assistant", text: "Short" })
        .build();

      render(<BranchToggle messageId={testMessageId("msg2")} chatTree={tree} onSelectMessage={vi.fn()} />);

      const button = screen.getByRole("button", { name: "Branch" });
      await user.click(button);

      const expectedPreview = `${"A".repeat(32)}...`;
      expect(screen.getByText(expectedPreview)).toBeInTheDocument();
    });

    it("displays role labels correctly", async () => {
      const user = userEvent.setup();
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Hello" })
        .addChild("msg1", { id: "msg2", role: "assistant", text: "Response 1" })
        .addChild("msg1", { id: "msg3", role: "assistant", text: "Response 2" })
        .build();

      render(<BranchToggle messageId={testMessageId("msg2")} chatTree={tree} onSelectMessage={vi.fn()} />);

      const button = screen.getByRole("button", { name: "Branch" });
      await user.click(button);

      // Both siblings are assistant messages, so their accessible names both start with the role label
      expect(screen.getByRole("button", { name: /^Assistant.*Response 1/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /^Assistant.*Response 2/i })).toBeInTheDocument();
    });
  });

  describe("Edge cases", () => {
    it("handles empty content gracefully", async () => {
      const user = userEvent.setup();
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Hello" })
        .addChild("msg1", { id: "msg2", role: "assistant", text: "" })
        .addChild("msg1", { id: "msg3", role: "assistant", text: "Response B" })
        .build();

      render(<BranchToggle messageId={testMessageId("msg2")} chatTree={tree} onSelectMessage={vi.fn()} />);

      const button = screen.getByRole("button", { name: "Branch" });
      await user.click(button);

      // Empty content should be handled by formatPreview
      expect(screen.getByText("Response B")).toBeInTheDocument();
    });

    it("handles whitespace-only messageId", () => {
      const tree = new ChatTreeBuilder().addRoot({ id: "msg1", role: "user", text: "Hello" }).build();

      render(<BranchToggle messageId={buildMessageId("   ")} chatTree={tree} onSelectMessage={vi.fn()} />);

      const button = screen.getByRole("button", { name: "Branch" });
      expect(button).toBeDisabled();
    });

    it("renders correctly when messageId is not found in tree", () => {
      const tree = new ChatTreeBuilder().addRoot({ id: "msg1", role: "user", text: "Hello" }).build();

      render(<BranchToggle messageId={buildMessageId("nonexistent")} chatTree={tree} onSelectMessage={vi.fn()} />);

      const button = screen.getByRole("button", { name: "Branch" });
      expect(button).toBeDisabled();
    });

    it("selects latest leaf when switching to sibling with children", async () => {
      const user = userEvent.setup();
      const onSelectMessage = vi.fn();
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Hello" })
        .addChild("msg1", { id: "msg2", role: "assistant", text: "Response A" })
        .addChild("msg1", {
          id: "msg3",
          role: "assistant",
          parts: [{ type: "text", text: "Response B" }],
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg3", { id: "msg4", role: "user", text: "Follow up", created_at: "2024-01-01T10:01:00Z" })
        .addChild("msg4", {
          id: "msg5",
          role: "assistant",
          parts: [{ type: "text", text: "Answer" }],
          created_at: "2024-01-01T10:02:00Z",
        })
        .build();

      render(<BranchToggle messageId={testMessageId("msg2")} chatTree={tree} onSelectMessage={onSelectMessage} />);

      const button = screen.getByRole("button", { name: "Branch" });
      await user.click(button);

      const branchButton = screen.getByRole("button", { name: /Assistant.*Response B/i });
      await user.click(branchButton);

      // Should select msg5 (latest leaf under msg3), not msg3
      expect(onSelectMessage).toHaveBeenCalledWith(testMessageId("msg5"));
    });

    it("handles siblings with multiple child branches", async () => {
      const user = userEvent.setup();
      const onSelectMessage = vi.fn();
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Question" })
        .addChild("msg1", { id: "msg2", role: "assistant", text: "Branch A" })
        .addChild("msg1", {
          id: "msg3",
          role: "assistant",
          parts: [{ type: "text", text: "Branch B" }],
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg3", {
          id: "msg4",
          role: "user",
          parts: [{ type: "text", text: "Branch B.1" }],
          created_at: "2024-01-01T10:01:00Z",
        })
        .addChild("msg3", {
          id: "msg5",
          role: "user",
          parts: [{ type: "text", text: "Branch B.2" }],
          created_at: "2024-01-01T10:02:00Z",
        })
        .addChild("msg4", {
          id: "msg6",
          role: "assistant",
          parts: [{ type: "text", text: "Answer B.1" }],
          created_at: "2024-01-01T10:03:00Z",
        })
        .addChild("msg5", {
          id: "msg7",
          role: "assistant",
          parts: [{ type: "text", text: "Answer B.2" }],
          created_at: "2024-01-01T10:04:00Z",
        })
        .build();

      render(<BranchToggle messageId={testMessageId("msg2")} chatTree={tree} onSelectMessage={onSelectMessage} />);

      const button = screen.getByRole("button", { name: "Branch" });
      await user.click(button);

      const branchButton = screen.getByRole("button", { name: /Assistant.*Branch B/i });
      await user.click(branchButton);

      // Should select msg7 (latest leaf among all branches under msg3)
      expect(onSelectMessage).toHaveBeenCalledWith(testMessageId("msg7"));
    });

    it("handles switching between siblings at root level", async () => {
      const user = userEvent.setup();
      const onSelectMessage = vi.fn();
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Root A", created_at: "2024-01-01T10:00:00Z" })
        .addRoot({ id: "msg2", role: "user", text: "Root B", created_at: "2024-01-01T10:01:00Z" })
        .addChild("msg1", {
          id: "msg3",
          role: "assistant",
          parts: [{ type: "text", text: "Response to A" }],
          created_at: "2024-01-01T10:02:00Z",
        })
        .addChild("msg2", {
          id: "msg4",
          role: "assistant",
          parts: [{ type: "text", text: "Response to B" }],
          created_at: "2024-01-01T10:03:00Z",
        })
        .build();

      render(<BranchToggle messageId={testMessageId("msg1")} chatTree={tree} onSelectMessage={onSelectMessage} />);

      const button = screen.getByRole("button", { name: "Branch" });
      await user.click(button);

      const branchButton = screen.getByRole("button", { name: /User.*Root B/i });
      await user.click(branchButton);

      // Should select msg4 (latest leaf under msg2)
      expect(onSelectMessage).toHaveBeenCalledWith(testMessageId("msg4"));
    });

    it("preserves popover state when clicking current branch", async () => {
      const user = userEvent.setup();
      const onSelectMessage = vi.fn();
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Hello" })
        .addChild("msg1", { id: "msg2", role: "assistant", text: "Response A" })
        .addChild("msg1", { id: "msg3", role: "assistant", text: "Response B" })
        .build();

      render(<BranchToggle messageId={testMessageId("msg2")} chatTree={tree} onSelectMessage={onSelectMessage} />);

      const button = screen.getByRole("button", { name: "Branch" });
      await user.click(button);

      const selectedBranchButton = screen.getByRole("button", { name: /Assistant.*Response A/i });
      await user.click(selectedBranchButton);

      // Should still call onSelectMessage (re-select same branch)
      expect(onSelectMessage).toHaveBeenCalledWith(testMessageId("msg2"));
    });

    it("handles messages with null or undefined IDs in siblings", async () => {
      const user = userEvent.setup();
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Hello" })
        .addChild("msg1", { id: "msg2", role: "assistant", text: "Response A" })
        .addChild("msg1", { id: "", role: "assistant", text: "Response B" })
        .build();

      render(<BranchToggle messageId={testMessageId("msg2")} chatTree={tree} onSelectMessage={vi.fn()} />);

      const button = screen.getByRole("button", { name: "Branch" });
      await user.click(button);

      // Should still render both branches (empty ID uses fallback key)
      expect(screen.getByText("Response A")).toBeInTheDocument();
      expect(screen.getByText("Response B")).toBeInTheDocument();
    });
  });
});
