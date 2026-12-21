import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import type { ChatHistoryResponse } from "@/features/chat/sessions/chatHistoryQueryTypes";
import type { SaveSessionResult } from "@/features/chat/sessions/chatSessionService";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { trustedSessionRevision, trustedSettlementGeneration } from "@/types/semantic-types.gen";
import { useChatSessionSavedHandler } from "./useChatSessionSavedHandler";

describe("useChatSessionSavedHandler", () => {
  it("promotes a new session identity, route, and canonical history cache after save-only success", () => {
    const queryClient = new QueryClient();
    const sessionId = buildSessionId("created-session");
    const canonicalMessage = {
      id: buildMessageId("canonical-message"),
      role: "user" as const,
      parts: [{ type: "text" as const, text: "saved note" }],
      session_id: sessionId,
      user_id: buildUserId("user-1"),
      parent_chat_message_id: null,
      created_at: "2026-02-20T00:00:00Z",
    };
    const session = {
      id: sessionId,
      user_id: buildUserId("user-1"),
      title: null,
      created_at: "2026-02-20T00:00:00Z",
      last_activity: "2026-02-20T00:00:00Z",
      revision: trustedSessionRevision(1),
    };
    queryClient.setQueryData(CACHE_KEYS.CHAT_HISTORY(sessionId), {
      export_info: { exported_at: "2026-02-20T00:00:00Z" },
      session,
      runtime_history: {
        status: "settled",
        session_id: sessionId,
        revision: trustedSessionRevision(1),
        settlement_generation: trustedSettlementGeneration(0),
        selection: { kind: "empty" },
        messages: [],
        workflow_history: [],
      },
      workflow_execution_history: { entries: [], next_cursor: null },
    } satisfies ChatHistoryResponse);
    const result: SaveSessionResult = {
      session,
      saved_message_count: 1,
      saved_messages: [canonicalMessage],
    };
    const navigate = vi.fn();
    const setCurrentSessionId = vi.fn();
    const onSessionPromoted = vi.fn();
    const invalidateQueries = vi.spyOn(queryClient, "invalidateQueries");
    const refetchQueries = vi.spyOn(queryClient, "refetchQueries");

    const { result: handler } = renderHook(() =>
      useChatSessionSavedHandler({
        currentSessionId: undefined,
        navigate,
        onSessionPromoted,
        queryClient,
        setCurrentSessionId,
      }),
    );

    act(() => handler.current(result));

    expect(setCurrentSessionId).toHaveBeenCalledWith(sessionId);
    expect(onSessionPromoted).toHaveBeenCalledExactlyOnceWith(sessionId);
    expect(navigate).toHaveBeenCalledWith(`${ROUTES.CHAT}/${sessionId}`, { replace: false });
    expect(onSessionPromoted.mock.invocationCallOrder[0]).toBeLessThan(navigate.mock.invocationCallOrder[0]);
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
    expect(refetchQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId) });
    expect(queryClient.getQueryData<ChatHistoryResponse>(CACHE_KEYS.CHAT_HISTORY(sessionId))?.runtime_history).toEqual(
      expect.objectContaining({ revision: session.revision, messages: [canonicalMessage] }),
    );
  });

  it("does not promote an already saved session", () => {
    const queryClient = new QueryClient();
    const sessionId = buildSessionId("existing-session");
    const session = {
      id: sessionId,
      user_id: buildUserId("user-1"),
      title: null,
      created_at: "2026-02-20T00:00:00Z",
      last_activity: "2026-02-20T00:00:00Z",
      revision: trustedSessionRevision(1),
    };
    const onSessionPromoted = vi.fn();
    const navigate = vi.fn();
    const { result: handler } = renderHook(() =>
      useChatSessionSavedHandler({
        currentSessionId: sessionId,
        navigate,
        onSessionPromoted,
        queryClient,
        setCurrentSessionId: vi.fn(),
      }),
    );

    act(() => handler.current({ session, saved_message_count: 0, saved_messages: [] }));

    expect(onSessionPromoted).not.toHaveBeenCalled();
    expect(navigate).not.toHaveBeenCalled();
  });

  it("keeps the existing behavior when no promotion callback is provided", () => {
    const queryClient = new QueryClient();
    const sessionId = buildSessionId("created-without-callback");
    const session = {
      id: sessionId,
      user_id: buildUserId("user-1"),
      title: null,
      created_at: "2026-02-20T00:00:00Z",
      last_activity: "2026-02-20T00:00:00Z",
      revision: trustedSessionRevision(1),
    };
    const navigate = vi.fn();
    const setCurrentSessionId = vi.fn();
    const { result: handler } = renderHook(() =>
      useChatSessionSavedHandler({ currentSessionId: undefined, navigate, queryClient, setCurrentSessionId }),
    );

    act(() => handler.current({ session, saved_message_count: 0, saved_messages: [] }));

    expect(setCurrentSessionId).toHaveBeenCalledExactlyOnceWith(sessionId);
    expect(navigate).toHaveBeenCalledExactlyOnceWith(`${ROUTES.CHAT}/${sessionId}`, { replace: false });
  });
});
