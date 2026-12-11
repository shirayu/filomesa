import type { ReactNode } from "react";
import { vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/features/chat/messages/actions", () => ({
  MessageActionBar: () => <div data-testid="message-action-bar">Action Bar</div>,
}));

vi.mock("@/features/chat/messages/editors", () => ({
  InlineMessageEditor: () => <div data-testid="message-editor">Message Editor</div>,
}));

vi.mock("@/features/chat/messages/branch", () => ({
  BranchToggle: () => <div data-testid="branch-toggle">Branch Toggle</div>,
}));

vi.mock("@/features/chat/messages/details", () => ({
  MessageDetails: () => <div data-testid="message-details">Message Details</div>,
}));

vi.mock("@/components/ui/markdown", () => ({
  Markdown: ({ children }: { children: string }) => <div data-testid="markdown">{children}</div>,
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({
    formatDisplay: (date: string) => date,
  }),
}));

vi.mock("@/features/chat/messages/hooks", () => ({
  useBranchNavigation: ({ messageId }: { messageId: string | null }) => {
    const createMockNode = (id: string, content: string) => ({
      message: {
        id,
        role: "user" as const,
        content,
        created_at: "2025-01-01T00:00:00Z",
      },
    });

    if (!messageId || messageId.trim().length === 0) {
      return {
        hasSiblings: false,
        sortedSiblings: [],
        currentIndex: -1,
        siblingPosition: null,
        formatPreview: (node: unknown) => {
          if (!node || typeof node !== "object") return "";
          const message = Reflect.get(node, "message");
          if (!message || typeof message !== "object") return "";
          const content = Reflect.get(message, "content");
          return typeof content === "string" ? content : "";
        },
        selectBranch: vi.fn(),
      };
    }

    const siblings = [
      createMockNode(buildMessageId("msg1"), "First message"),
      createMockNode(buildMessageId("msg2"), "Second message"),
      createMockNode(buildMessageId("msg3"), "Third message"),
    ];

    const currentIndex = siblings.findIndex((s) => s.message.id === messageId);

    return {
      hasSiblings: siblings.length > 1,
      sortedSiblings: siblings,
      currentIndex,
      siblingPosition: currentIndex >= 0 ? { current: currentIndex + 1, total: siblings.length } : null,
      formatPreview: (node: (typeof siblings)[0]) => node.message.content,
      selectBranch: vi.fn(),
    };
  },
}));

vi.mock("@/components/ui/button", () => ({
  Button: ({ children, onClick, ...rest }: { children: ReactNode; onClick?: () => void }) => (
    <button type="button" onClick={onClick} {...rest}>
      {children}
    </button>
  ),
}));

export const mockChatMessageItemDependencies = () => undefined;
