import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { MessageContextSelectionBadge } from "./MessageContextSelectionBadge";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

describe("MessageContextSelectionBadge", () => {
  it("shows actual selection counts without hover and hides all-history and unknown counts", () => {
    const message = createTestMessage({ id: "context-count", role: "assistant", text: "Answer" });
    message.generation_request = {
      ...message.generation_request,
      chat_prompt_config: { history_message_count: 5 },
      context_selection: { message_ids: [], selected_message_count: 3 },
    };
    const { rerender } = render(<MessageContextSelectionBadge message={message} isVisible />);
    expect(screen.getByTestId("context-selection-badge")).toHaveTextContent(
      "chat.messageDetails.contextSelection.lastN",
    );

    message.generation_request = {
      ...message.generation_request,
      chat_prompt_config: { history_message_count: null },
      context_selection: { message_ids: [], selected_message_count: 3 },
    };
    rerender(<MessageContextSelectionBadge message={message} isVisible />);
    expect(screen.queryByTestId("context-selection-badge")).not.toBeInTheDocument();

    message.generation_request = {
      ...message.generation_request,
      chat_prompt_config: { history_message_count: 5 },
      context_selection: { message_ids: [] },
    };
    rerender(<MessageContextSelectionBadge message={message} isVisible />);
    expect(screen.queryByTestId("context-selection-badge")).not.toBeInTheDocument();
  });
});
