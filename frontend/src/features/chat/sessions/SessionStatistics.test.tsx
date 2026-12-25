import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatSessionStatisticsResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { parseDurationMilliseconds, parseTokenCount, trustedSessionRevision } from "@/types/semantic-types.gen";
import { chatSessionService } from "./chatSessionService";
import { SessionInfoButton } from "./SessionInfoButton";

const statistics = (generationCount: number): ChatSessionStatisticsResponse => ({
  generation_count: generationCount,
  failed_count: 1,
  aborted_count: 0,
  prompt_tokens: null,
  completion_tokens: null,
  total_tokens: parseTokenCount(12_345),
  missing_total_tokens_count: 1,
  total_duration_ms: parseDurationMilliseconds(2500),
  average_time_to_first_token_ms: null,
});

const answer = (id: string, isStreaming = false): Message => ({
  id: buildMessageId(id),
  session_id: buildSessionId("session"),
  user_id: buildUserId("user"),
  parent_chat_message_id: null,
  role: "assistant",
  parts: [{ type: "text", text: id }],
  created_at: "2026-12-24T00:00:00Z",
  isStreaming,
});

const read = vi.fn<typeof chatSessionService.getSessionStatistics>();

beforeEach(() => {
  read.mockReset();
  vi.spyOn(chatSessionService, "getSessionStatistics").mockImplementation(read);
});

const renderPanel = () => {
  const client = new QueryClient();
  const panel = (messages: Message[], metadataRevision = 1) => (
    <QueryClientProvider client={client}>
      <SessionInfoButton
        sessionId={buildSessionId("session")}
        versions={{
          historyRevision: trustedSessionRevision(1),
          settlementGeneration: undefined,
          metadataRevision: trustedSessionRevision(metadataRevision),
        }}
        messages={messages}
      />
    </QueryClientProvider>
  );
  const view = render(panel([answer("first")]));
  return {
    change: (messages: Message[], metadataRevision?: number) => view.rerender(panel(messages, metadataRevision)),
  };
};

const toggle = () => userEvent.click(screen.getByRole("button", { name: "Session Information" }));
const answerCount = () => screen.getByTestId("session-statistics-answers");

describe("session statistics", () => {
  it("shows the server totals and marks unrecorded values", async () => {
    read.mockResolvedValue(statistics(3));
    renderPanel();
    await toggle();

    await waitFor(() => expect(answerCount()).toHaveTextContent(/^3$/));
    expect(screen.getByTestId("session-statistics-totalTokens")).toHaveTextContent(/^12,345$/);
    expect(screen.getByTestId("session-statistics-inputTokens")).toHaveTextContent(/^—$/);
    expect(screen.getByTestId("session-statistics-generationTime")).toHaveTextContent(/^2\.5 sec$/);
    expect(screen.getByTestId("session-statistics-averageTimeToFirstToken")).toHaveTextContent(/^—$/);
  });

  it("requests nothing while closed and reads the latest totals when reopened", async () => {
    read.mockResolvedValueOnce(statistics(1)).mockResolvedValueOnce(statistics(2));
    const panel = renderPanel();
    expect(read).not.toHaveBeenCalled();

    await toggle();
    await waitFor(() => expect(answerCount()).toHaveTextContent(/^1$/));
    await toggle();
    panel.change([answer("first"), answer("second")], 2);
    expect(read).toHaveBeenCalledTimes(1);

    await toggle();
    await waitFor(() => expect(answerCount()).toHaveTextContent(/^2$/));
  });

  it("reads again for a finished answer or another tab's change, but not while an answer streams", async () => {
    read.mockResolvedValueOnce(statistics(1)).mockResolvedValueOnce(statistics(2)).mockResolvedValueOnce(statistics(5));
    const panel = renderPanel();
    await toggle();
    await waitFor(() => expect(answerCount()).toHaveTextContent(/^1$/));

    panel.change([answer("first"), answer("second", true)]);
    expect(read).toHaveBeenCalledTimes(1);

    panel.change([answer("first"), answer("second")]);
    await waitFor(() => expect(answerCount()).toHaveTextContent(/^2$/));

    panel.change([answer("first"), answer("second")], 2);
    await waitFor(() => expect(answerCount()).toHaveTextContent(/^5$/));
  });

  it("keeps the newer totals when an older request answers late", async () => {
    let answerOlder: (value: ChatSessionStatisticsResponse) => void = () => {};
    const older = new Promise<ChatSessionStatisticsResponse>((resolve) => {
      answerOlder = resolve;
    });
    read.mockReturnValueOnce(older).mockResolvedValueOnce(statistics(2));
    const panel = renderPanel();
    await toggle();

    panel.change([answer("first"), answer("second")]);
    await waitFor(() => expect(answerCount()).toHaveTextContent(/^2$/));
    await act(async () => answerOlder(statistics(1)));

    expect(answerCount()).toHaveTextContent(/^2$/);
  });

  it("reports a failed read", async () => {
    read.mockRejectedValue({ status: 404 });
    renderPanel();
    await toggle();

    expect(await screen.findByRole("alert")).toHaveTextContent("Statistics could not be loaded.");
  });
});
