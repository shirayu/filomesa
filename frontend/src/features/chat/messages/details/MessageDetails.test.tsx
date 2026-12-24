import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { HISTORY_MESSAGE_SELECTION } from "@/types/api/contracts.gen";
import type { ChatTree, Message } from "@/types/chat";
import { parseErrorId, trustedDurationMilliseconds, trustedTokenCount } from "@/types/semantic-types.gen";
import { MessageContextSelectionBadge } from "../components/MessageContextSelectionBadge";
import { MessageDetails } from "./MessageDetails";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, options?: { count?: number }) => (options?.count === undefined ? key : `${key}:${options.count}`),
  }),
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({
    formatDisplay: (value: string) => `formatted:${value}`,
  }),
}));

const mockFindNodeById = vi.fn();
const mockFindParentNode = vi.fn();

vi.mock("@/features/chat/messages/tree", () => ({
  findNodeById: (...args: unknown[]) => mockFindNodeById(...args),
  findParentNode: (...args: unknown[]) => mockFindParentNode(...args),
}));

vi.mock("@/components/ui/tooltip", () => ({
  TooltipProvider: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  Tooltip: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  TooltipTrigger: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  TooltipContent: ({ children }: { children: ReactNode }) => <div>{children}</div>,
}));

const createMessage = (overrides?: Partial<Message>): Message => ({
  id: buildMessageId("msg-1"),
  role: "assistant",
  parts: [{ type: "text", text: "Hello" }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: buildMessageId("parent-1"),
  created_at: "2024-01-01T00:00:00.000Z",
  generation_request: {
    model: "gpt-4",
    prompt_length: 1200,
    prefix_length: 50,
    chat_params: {
      temperature: 0.7,
      notes: "line 1\nline 2",
      options: [true, { nested: 1 }, null],
    },
    chat_prompt_config: {
      history_message_count: 3,
      manual_prompt_template: {
        before_system: "system prompt",
        after_system: "context\nvalue",
        before_user: "   ",
      },
    },
  },
  generation_result: {
    finish_reason: "stop",
    token_usage: {
      prompt_tokens: trustedTokenCount(80),
      completion_tokens: trustedTokenCount(40),
      total_tokens: trustedTokenCount(120),
    },
  },
  generation_telemetry: {
    started_at: "2024-01-01T00:00:00.000Z",
    completed_at: "2024-01-01T00:00:02.000Z",
    time_to_first_token_ms: trustedDurationMilliseconds(500),
  },
  isStreaming: false,
  ...overrides,
});

const chatTree: ChatTree = {
  roots: [
    { message: createMessage({ id: buildMessageId("root-1") }), children: [] },
    {
      message: createMessage({ id: buildMessageId("msg-1") }),
      children: [{ message: createMessage({ id: buildMessageId("child-1") }), children: [] }],
    },
  ],
  nodeMap: new Map(),
};

describe("MessageDetails", () => {
  beforeEach(() => {
    mockFindNodeById.mockReset();
    mockFindParentNode.mockReset();
  });

  it("renders metadata, hierarchy, and allows toggling JSON view", async () => {
    mockFindNodeById.mockReturnValue({ children: [{}, {}] });
    mockFindParentNode.mockReturnValue({ children: [{}, {}, {}] });
    const message = createMessage();
    const user = userEvent.setup();

    render(<MessageDetails message={message} chatTree={chatTree} />);
    await user.click(screen.getByRole("button", { name: "chat.messageDetails.viewDetails" }));

    expect(screen.getByText("chat.messageDetails.title")).toBeInTheDocument();
    expect(screen.getByText("chat.messageDetails.assistant")).toBeInTheDocument();
    expect(screen.getAllByText("formatted:2024-01-01T00:00:00.000Z").length).toBeGreaterThan(0);
    expect(screen.getByText("120")).toBeInTheDocument();
    expect(
      screen.getByText("chat.messageDetails.siblingCountIncludingSelf", {
        exact: false,
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("2.00s")).toBeInTheDocument();
    expect(screen.getByText("500ms")).toBeInTheDocument();
    expect(screen.getByText("20.00 tokens/s")).toBeInTheDocument();
    expect(screen.getByText("system prompt")).toBeInTheDocument();
    expect(screen.getByText(/context\s+value/)).toBeInTheDocument();
    expect(screen.getByText('chat.messageDetails.yes, {"nested":1}, -')).toBeInTheDocument();

    const toggleButton = screen.getByRole("button", { name: "chat.messageDetails.viewJson" });
    await user.click(toggleButton);

    expect(screen.getByText(/"temperature": 0.7/)).toBeInTheDocument();
    expect(screen.getByText(/"history_message_count": 3/)).toBeInTheDocument();

    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "chat.messageDetails.viewDetails" }),
    );
    expect(screen.getByText("system prompt")).toBeInTheDocument();
  });

  it("shows the recorded failure diagnosis and omits what was not recorded", async () => {
    mockFindNodeById.mockReturnValue(null);
    mockFindParentNode.mockReturnValue(null);
    const message = createMessage({
      generation_result: {
        failure: {
          source: "client_reported",
          error_id: parseErrorId("0190f3f0-0000-7000-8000-000000000001"),
          error_code: "error.externalApi.openaiStreamInterrupted",
        },
      },
    });

    const user = userEvent.setup();
    render(<MessageDetails message={message} chatTree={chatTree} />);
    await user.click(screen.getByRole("button", { name: "chat.messageDetails.viewDetails" }));

    expect(screen.getByText("chat.messageDetails.failureClientReported")).toBeInTheDocument();
    expect(screen.getByText("0190f3f0-0000-7000-8000-000000000001")).toBeInTheDocument();
    expect(screen.getByText("error.externalApi.openaiStreamInterrupted")).toBeInTheDocument();
    expect(screen.queryByText("chat.messageDetails.failurePhase:")).not.toBeInTheDocument();
  });

  it("shows unavailableAborted for token usage when aborted without usage data", async () => {
    mockFindNodeById.mockReturnValue(null);
    mockFindParentNode.mockReturnValue(null);

    const message = createMessage({
      generation_request: {
        model: "gpt-4",
        prompt_length: null,
        prefix_length: null,
        chat_params: null,
        chat_prompt_config: null,
      },
      generation_result: {
        finish_reason: "aborted",
        token_usage: {
          prompt_tokens: null,
          completion_tokens: null,
          total_tokens: null,
        },
      },
      generation_telemetry: {
        started_at: null,
        completed_at: null,
        time_to_first_token_ms: null,
      },
    });

    const user = userEvent.setup();
    render(<MessageDetails message={message} chatTree={chatTree} />);
    await user.click(screen.getByRole("button", { name: "chat.messageDetails.viewDetails" }));

    expect(screen.getByText("gpt-4")).toBeInTheDocument();
    expect(screen.getAllByText("chat.messageDetails.unavailableAborted").length).toBeGreaterThan(0);
  });

  it.each([
    {
      historyMessageCount: null,
      historyMessageSelection: HISTORY_MESSAGE_SELECTION.COMPLETED_USER_ASSISTANT_PAIRS,
      selectedMessageCount: 0,
      expectedLimit: "chat.messageDetails.contextSelection.setting.noLimit",
      expectedRule: "chat.messageDetails.contextSelection.selectionRule.completedPairs",
    },
    {
      historyMessageCount: null,
      historyMessageSelection: null,
      selectedMessageCount: 3,
      expectedLimit: "chat.messageDetails.contextSelection.setting.noLimit",
      expectedRule: null,
    },
    {
      historyMessageCount: 0,
      historyMessageSelection: null,
      selectedMessageCount: 0,
      expectedLimit: "chat.messageDetails.contextSelection.setting.currentOnly",
      expectedRule: null,
    },
    {
      historyMessageCount: 5,
      historyMessageSelection: HISTORY_MESSAGE_SELECTION.COMPLETED_USER_ASSISTANT_PAIRS,
      selectedMessageCount: 3,
      expectedLimit: "chat.messageDetails.contextSelection.setting.lastN:5",
      expectedRule: "chat.messageDetails.contextSelection.selectionRule.completedPairs",
    },
    {
      historyMessageCount: null,
      historyMessageSelection: null,
      selectedMessageCount: undefined,
      messageIds: [buildMessageId("saved-history-message")],
      expectedLimit: "chat.messageDetails.contextSelection.setting.noLimit",
      expectedRule: null,
    },
  ])("displays the history limit, selection rule, and actual prior count separately", async (scenario) => {
    mockFindNodeById.mockReturnValue(null);
    mockFindParentNode.mockReturnValue(null);

    const message = createMessage({
      generation_request: {
        model: "gpt-4",
        prompt_length: null,
        prefix_length: null,
        chat_params: null,
        chat_prompt_config: {
          history_message_count: scenario.historyMessageCount,
          history_message_selection: scenario.historyMessageSelection,
        },
        context_selection: {
          message_ids: scenario.messageIds ?? [],
          selected_message_count: scenario.selectedMessageCount,
        },
      },
    });
    const user = userEvent.setup();
    render(
      <>
        <MessageDetails message={message} />
        <MessageContextSelectionBadge message={message} isVisible />
      </>,
    );
    await user.click(screen.getByRole("button", { name: "chat.messageDetails.viewDetails" }));

    expect(
      screen.getByText("chat.messageDetails.contextSelection.historyLimitLabel:", { exact: false }),
    ).toBeInTheDocument();
    expect(screen.getByText(scenario.expectedLimit)).toBeInTheDocument();
    expect(screen.getByText("chat.messageDetails.contextSelection.countLabel:", { exact: false })).toBeInTheDocument();
    expect(
      screen.getByText(
        scenario.selectedMessageCount === undefined
          ? "chat.messageDetails.contextSelection.unknownCount"
          : `chat.messageDetails.contextSelection.count:${scenario.selectedMessageCount}`,
      ),
    ).toBeInTheDocument();
    if (scenario.expectedRule) {
      expect(
        screen.getByText("chat.messageDetails.contextSelection.selectionRuleLabel:", { exact: false }),
      ).toBeInTheDocument();
      expect(screen.getByText(scenario.expectedRule)).toBeInTheDocument();
    } else {
      expect(
        screen.queryByText("chat.messageDetails.contextSelection.selectionRuleLabel:", { exact: false }),
      ).not.toBeInTheDocument();
    }
    if (scenario.historyMessageCount === null) {
      expect(screen.queryByTestId("context-selection-badge")).not.toBeInTheDocument();
    } else if (scenario.historyMessageCount === 0) {
      expect(screen.getByTestId("context-selection-badge")).toHaveTextContent(
        "chat.messageDetails.contextSelection.currentOnly",
      );
    } else {
      expect(screen.getByTestId("context-selection-badge")).toHaveTextContent(
        `chat.messageDetails.contextSelection.lastN:${scenario.selectedMessageCount}`,
      );
    }
  });

  it("does not infer included history count from saved IDs when the count is unavailable", async () => {
    mockFindNodeById.mockReturnValue(null);
    mockFindParentNode.mockReturnValue(null);

    const message = createMessage({
      generation_request: {
        model: "gpt-4",
        prompt_length: null,
        prefix_length: null,
        chat_params: null,
        chat_prompt_config: { history_message_count: 5 },
        context_selection: { message_ids: [buildMessageId("saved-history-message")] },
      },
    });
    const user = userEvent.setup();
    render(
      <>
        <MessageDetails message={message} />
        <MessageContextSelectionBadge message={message} isVisible />
      </>,
    );
    await user.click(screen.getByRole("button", { name: "chat.messageDetails.viewDetails" }));

    expect(screen.getByText("chat.messageDetails.contextSelection.unknownCount")).toBeInTheDocument();
    expect(screen.queryByTestId("context-selection-badge")).not.toBeInTheDocument();
  });

  it("shows fallbacks when metadata or hierarchy info is missing", async () => {
    mockFindNodeById.mockReturnValue(null);
    mockFindParentNode.mockReturnValue(null);

    const message = createMessage({
      parent_chat_message_id: null,
      isStreaming: true,
      generation_request: undefined,
      generation_result: undefined,
      generation_telemetry: undefined,
    });

    const user = userEvent.setup();
    render(<MessageDetails message={message} chatTree={undefined} />);
    await user.click(screen.getByRole("button", { name: "chat.messageDetails.viewDetails" }));

    expect(screen.getAllByText("chat.messageDetails.none").length).toBeGreaterThan(0);
    expect(
      screen.queryByRole("region", { name: "chat.messageDetails.contextSelection.title" }),
    ).not.toBeInTheDocument();
    expect(screen.getAllByText("-").length).toBeGreaterThan(0);
    expect(screen.getAllByText("chat.messageDetails.yes").length).toBeGreaterThan(0);
  });
});
