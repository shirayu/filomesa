import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { GenerationFailure } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { parseErrorId } from "@/types/semantic-types.gen";
import { chatSessionService } from "./chatSessionService";
import { SessionInfoButton } from "./SessionInfoButton";

const OLDER_ID = "0190f3f0-0000-7000-8000-000000000001";
const NEWER_ID = "0190f3f0-0000-7000-8000-000000000002";

const answer = (id: string, createdAt: string, failure?: GenerationFailure): Message => ({
  id: buildMessageId(id),
  session_id: buildSessionId("session"),
  user_id: buildUserId("user"),
  parent_chat_message_id: null,
  role: "assistant",
  parts: [{ type: "text", text: id }],
  created_at: createdAt,
  generation_result: failure ? { failure } : { finish_reason: "stop" },
});

beforeEach(() => {
  vi.spyOn(chatSessionService, "getSessionStatistics").mockReturnValue(new Promise(() => {}));
});

const openPanel = async (messages: Message[]) => {
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SessionInfoButton
        sessionId={buildSessionId("session")}
        versions={{ historyRevision: undefined, settlementGeneration: undefined, metadataRevision: undefined }}
        messages={messages}
      />
    </QueryClientProvider>,
  );
  expect(screen.queryByTestId("session-info-content")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Session Information" }));
  return within(screen.getByTestId("session-info-content"));
};

describe("SessionInfoButton", () => {
  it("reports no failures without a latest failure section", async () => {
    const aborted: Message = {
      ...answer("stopped", "2026-12-24T01:00:00Z"),
      generation_result: { finish_reason: "aborted" },
    };
    const panel = await openPanel([answer("done", "2026-12-24T00:00:00Z"), aborted]);

    expect(panel.getByTestId("session-info-failure-count")).toHaveTextContent(/^0$/);
    expect(panel.queryByText("Latest Failure")).not.toBeInTheDocument();
  });

  it("shows the diagnosis of a single failure", async () => {
    const panel = await openPanel([
      answer("failed", "2026-12-24T00:00:00Z", {
        source: "server_observed",
        error_id: parseErrorId(OLDER_ID),
        error_code: "error.externalApi.modelLoadError",
      }),
    ]);

    expect(panel.getByTestId("session-info-failure-count")).toHaveTextContent(/^1$/);
    expect(panel.getByText("Observed by the server")).toBeInTheDocument();
    expect(panel.getByText(OLDER_ID)).toBeInTheDocument();
    expect(panel.getByText("Failed to load model. Please try again later.")).toBeInTheDocument();
  });

  it("counts every failure and details the newest by time, not by list position", async () => {
    const panel = await openPanel([
      answer("newer", "2026-12-24T01:00:00+00:00", { source: "client_reported", error_id: parseErrorId(NEWER_ID) }),
      answer("older", "2026-12-24T09:30:00+09:00", { source: "server_observed", error_id: parseErrorId(OLDER_ID) }),
    ]);

    expect(panel.getByTestId("session-info-failure-count")).toHaveTextContent(/^2$/);
    expect(panel.getByText(NEWER_ID)).toBeInTheDocument();
    expect(panel.getByText("Reported by the browser or an import")).toBeInTheDocument();
    expect(panel.queryByText(OLDER_ID)).not.toBeInTheDocument();
  });
});
