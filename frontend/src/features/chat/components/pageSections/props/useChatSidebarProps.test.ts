import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import { createChatPageStateFixture } from "@/features/chat/facade/__tests__/chatPageStateFixture";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { useChatSidebarProps } from "./useChatSidebarProps";

type ChatPageStateLike = Parameters<typeof useChatSidebarProps>[0]["state"];

const makeActivityLog = (id: string): ActivityLogEntry => ({
  kind: "error",
  id,
  timestamp: "2026-01-01T00:00:00.000Z",
  source: "stream",
  message: "stream failed",
  errorName: "error.chat.general",
});

const createState = (): ChatPageStateLike => {
  const state = createChatPageStateFixture();
  state.ui.isParametersSidebarOpen = true;
  state.session.sessionId = buildSessionId("session-1");
  state.params.activityLogs = [makeActivityLog("log-1")];
  state.params.clearActivityLogs = vi.fn();
  return state;
};

describe("useChatSidebarProps", () => {
  it("maps activity log props through to the sidebar section", () => {
    const state = createState();

    const { result } = renderHook(() =>
      useChatSidebarProps({
        state,
      }),
    );

    expect(result.current.tabs?.activity?.logs).toBe(state.params.activityLogs);
    expect(result.current.tabs?.activity?.clearLogs).toBe(state.params.clearActivityLogs);
    expect(result.current.tabs?.execution?.sessionId).toBe(buildSessionId("session-1"));
    expect(result.current.tabs?.execution?.isTempMode).toBe(false);
  });

  it("maps active branch messages and chatTree through to the outline contract", () => {
    const state = createState();
    const tree = new ChatTreeBuilder().addRoot({ id: "m1", role: "user" }).build();
    state.chat.data.chatTree = tree;
    state.chat.data.messages = [tree.roots[0]!.message];
    state.chat.data.activeMessageId = testMessageId("m1");

    const { result } = renderHook(() =>
      useChatSidebarProps({
        state,
      }),
    );

    expect(result.current.tabs?.outline?.messages).toBe(state.chat.data.messages);
    expect(result.current.tabs?.outline?.chatTree).toBe(tree);
    expect(result.current.tabs?.outline?.activeMessageId).toBe(testMessageId("m1"));
  });

  it("routes outline row jumps through mergeChatParams with the row's messageId", () => {
    const state = createState();
    state.helpers.mergeChatParams = vi.fn();

    const { result } = renderHook(() =>
      useChatSidebarProps({
        state,
      }),
    );

    result.current.tabs?.outline?.onJumpToMessage(testMessageId("m2"));

    expect(state.helpers.mergeChatParams).toHaveBeenCalledWith({ messageId: testMessageId("m2") });
  });
});
