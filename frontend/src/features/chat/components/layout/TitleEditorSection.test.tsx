import { render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { createUserMessage, type Message } from "@/types/chat";
import { TitleEditorSection } from "./TitleEditorSection";

vi.mock("@/features/chat/sessions/InlineTitleEditor", () => ({
  InlineTitleEditor: () => <div data-testid="inline-title-editor" />,
}));

const createProps = (
  overrides: {
    messages?: Message[];
    tempChatTitle?: string | null;
    sessionId?: ReturnType<typeof buildSessionId>;
    sessionInfo?: { title?: string | null; created_at?: string | null; last_activity?: string | null } | null;
    titleActions?: ReactNode;
  } = {},
) => ({
  titleIdentity: {
    sessionId: overrides.sessionId,
    sessionInfo: overrides.sessionInfo,
    isTempMode: true,
    tempChatTitle: overrides.tempChatTitle ?? null,
    fallbackTitle: "Untitled",
  },
  titleEditorInputs: {
    canSendMessage: false,
    selectedModelForTitle: null,
    messages: overrides.messages ?? [],
    automationWorkflows: [],
  },
  titleActions: overrides.titleActions,
  onTempChatTitleChange: vi.fn(),
  renderBranchControls: () => null,
  t: (key: string) => key,
});

describe("TitleEditorSection", () => {
  it("hides the temporary-chat title row while the chat is empty", () => {
    render(<TitleEditorSection {...createProps()} />);

    expect(screen.queryByTestId("inline-title-editor")).not.toBeInTheDocument();
  });

  it("shows the temporary-chat title row after a message exists", () => {
    render(<TitleEditorSection {...createProps({ messages: [createUserMessage("Hello")] })} />);

    expect(screen.getByTestId("inline-title-editor")).toBeInTheDocument();
  });

  it("keeps saved-chat title actions visible while session metadata is unavailable", () => {
    render(
      <TitleEditorSection
        {...createProps({
          sessionId: buildSessionId("saved-chat-metadata-loading"),
          messages: [createUserMessage("Hello")],
          titleActions: <button type="button">Export</button>,
        })}
      />,
    );

    expect(screen.getByRole("button", { name: "Export" })).toBeInTheDocument();
    expect(screen.queryByTestId("inline-title-editor")).not.toBeInTheDocument();
  });
});
