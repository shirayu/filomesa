import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { render, screen } from "@/test/utils/test-utils";
import type { ChatSessionResponse } from "@/types/api/types.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { ChatHistorySessionCollection } from "./ChatHistorySessionCollection";

const createSession = (overrides: Partial<ChatSessionResponse>): ChatSessionResponse => ({
  id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  title: "Session One",
  created_at: "2024-01-01T00:00:00.000Z",
  last_activity: "2024-01-01T00:00:00.000Z",
  revision: trustedSessionRevision(1),
  ...overrides,
});

const renderCollection = (sessions: ChatSessionResponse[]) =>
  render(
    <ChatHistorySessionCollection
      data={{
        sessions,
        allSessionsSelected: false,
        selectedSessionCount: 0,
        selectedSessionIds: new Set(),
        isExporting: false,
        exportingSessionId: null,
      }}
      interaction={{
        formatDisplay: (value: string) => `formatted-${value}`,
        onNavigate: vi.fn(),
        onToggleSession: vi.fn(),
        onToggleSelectAll: vi.fn(),
        onDeleteSelected: vi.fn(),
        onClearSelection: vi.fn(),
        onExportSelected: vi.fn(),
        onExportSession: vi.fn(),
      }}
    />,
  );

describe("ChatHistorySessionCollection", () => {
  it("toggles a session from the selection rail without navigating", async () => {
    const user = userEvent.setup();
    const onNavigate = vi.fn();
    const onToggleSession = vi.fn();
    const session = createSession({ id: buildSessionId("session-1") });

    render(
      <ChatHistorySessionCollection
        data={{
          sessions: [session],
          allSessionsSelected: false,
          selectedSessionCount: 0,
          selectedSessionIds: new Set(),
          isExporting: false,
          exportingSessionId: null,
        }}
        interaction={{
          formatDisplay: (value: string) => `formatted-${value}`,
          onNavigate,
          onToggleSession,
          onToggleSelectAll: vi.fn(),
          onDeleteSelected: vi.fn(),
          onClearSelection: vi.fn(),
          onExportSelected: vi.fn(),
          onExportSession: vi.fn(),
        }}
      />,
    );

    const checkbox = screen.getByRole("checkbox", { name: /Session One/ });
    const selectionRail = checkbox.closest("label");
    if (!selectionRail) throw new Error("Expected selection rail label");

    await user.click(selectionRail);

    expect(onToggleSession).toHaveBeenCalledWith(session.id, true);
    expect(onNavigate).not.toHaveBeenCalled();
  });

  it("shows message count alongside the existing preview when metadata and preview are present", () => {
    renderCollection([
      createSession({
        id: buildSessionId("session-1"),
        title: "Session One",
        metadata: { message_count: 7, models_used: null },
        preview: "Hello there, this is the preview text",
      }),
    ]);

    expect(screen.getByText("7 messages")).toBeInTheDocument();
    expect(screen.getByText("Hello there, this is the preview text")).toBeInTheDocument();
  });

  it("omits message count when metadata is null, shows 0 messages when count is zero, and keeps the noPreview fallback", () => {
    renderCollection([
      createSession({
        id: buildSessionId("session-1"),
        title: "Session One",
        metadata: null,
        preview: null,
      }),
      createSession({
        id: buildSessionId("session-2"),
        title: "Second Session",
        metadata: { message_count: 0, models_used: null },
        preview: null,
      }),
    ]);

    expect(screen.getAllByText(/messages$/)).toHaveLength(1);
    expect(screen.getByText("0 messages")).toBeInTheDocument();
    expect(screen.getAllByText("No message preview")).toHaveLength(2);
  });
});
