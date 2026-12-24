import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderDiscardableHook } from "@/test/utils/discarded-render";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { SessionId } from "@/types/semantic-types.gen";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "../shared/chatBoundaryKey";
import { useChatComposerScope } from "./useChatComposerScope";

const noRouteSessionId = (): SessionId | undefined => undefined;

describe("useChatComposerScope", () => {
  it("keeps the same composer scope when a new chat is promoted by its initial save", () => {
    const sessionId = buildSessionId("10000000-0000-4000-8000-000000000001");
    const { result, rerender } = renderHook(
      ({ routeSessionId }: { routeSessionId: SessionId | undefined }) => useChatComposerScope(routeSessionId, false),
      { initialProps: { routeSessionId: noRouteSessionId() } },
    );

    expect(result.current.sessionScopeKey).toBe(CHAT_BOUNDARY_KEYS.new);
    act(() => result.current.markSessionPromoted(sessionId));
    rerender({ routeSessionId: sessionId });
    rerender({ routeSessionId: sessionId });

    expect(result.current.sessionScopeKey).toBe(CHAT_BOUNDARY_KEYS.new);
  });

  it("changes composer scope when navigating from a new chat to a saved session", () => {
    const sessionId = buildSessionId("10000000-0000-4000-8000-000000000002");
    const { result, rerender } = renderHook(
      ({ routeSessionId }: { routeSessionId: SessionId | undefined }) => useChatComposerScope(routeSessionId, false),
      { initialProps: { routeSessionId: noRouteSessionId() } },
    );

    rerender({ routeSessionId: sessionId });

    expect(result.current.sessionScopeKey).toBe(createSessionChatBoundaryKey(sessionId));
  });

  it("changes scope after promotion when navigating to another saved session", () => {
    const promotedSessionId = buildSessionId("10000000-0000-4000-8000-000000000003");
    const otherSessionId = buildSessionId("10000000-0000-4000-8000-000000000004");
    const { result, rerender } = renderHook(
      ({ routeSessionId }: { routeSessionId: SessionId | undefined }) => useChatComposerScope(routeSessionId, false),
      { initialProps: { routeSessionId: noRouteSessionId() } },
    );

    act(() => result.current.markSessionPromoted(promotedSessionId));
    rerender({ routeSessionId: promotedSessionId });
    expect(result.current.sessionScopeKey).toBe(CHAT_BOUNDARY_KEYS.new);

    rerender({ routeSessionId: otherSessionId });
    expect(result.current.sessionScopeKey).toBe(createSessionChatBoundaryKey(otherSessionId));
  });

  it("resets after leaving a promoted session and does not reuse its promotion marker", () => {
    const promotedSessionId = buildSessionId("10000000-0000-4000-8000-000000000006");
    const { result, rerender } = renderHook(
      ({ routeSessionId }: { routeSessionId: SessionId | undefined }) => useChatComposerScope(routeSessionId, false),
      { initialProps: { routeSessionId: noRouteSessionId() } },
    );

    act(() => result.current.markSessionPromoted(promotedSessionId));
    rerender({ routeSessionId: promotedSessionId });
    expect(result.current.sessionScopeKey).toBe(CHAT_BOUNDARY_KEYS.new);

    rerender({ routeSessionId: noRouteSessionId() });
    expect(result.current.sessionScopeKey).toBe(CHAT_BOUNDARY_KEYS.empty);

    rerender({ routeSessionId: promotedSessionId });
    expect(result.current.sessionScopeKey).toBe(createSessionChatBoundaryKey(promotedSessionId));

    rerender({ routeSessionId: noRouteSessionId() });
    const nextSessionId = buildSessionId("10000000-0000-4000-8000-000000000007");
    act(() => result.current.markSessionPromoted(nextSessionId));
    rerender({ routeSessionId: nextSessionId });
    expect(result.current.sessionScopeKey).toBe(CHAT_BOUNDARY_KEYS.new);

    rerender({ routeSessionId: noRouteSessionId() });
    expect(result.current.sessionScopeKey).toBe(CHAT_BOUNDARY_KEYS.empty);
  });

  it("changes scope when leaving temporary chat mode", () => {
    const { result, rerender } = renderHook(
      ({ isTempMode }: { isTempMode: boolean }) => useChatComposerScope(undefined, isTempMode),
      { initialProps: { isTempMode: true } },
    );

    expect(result.current.sessionScopeKey).toBe(CHAT_BOUNDARY_KEYS.temp);
    rerender({ isTempMode: false });

    expect(result.current.sessionScopeKey).toBe(CHAT_BOUNDARY_KEYS.new);
  });

  it("does not treat a temporary chat save as an initial new-chat promotion", () => {
    const sessionId = buildSessionId("10000000-0000-4000-8000-000000000005");
    const { result, rerender } = renderHook(
      ({ routeSessionId, isTempMode }: { routeSessionId: SessionId | undefined; isTempMode: boolean }) =>
        useChatComposerScope(routeSessionId, isTempMode),
      { initialProps: { routeSessionId: noRouteSessionId(), isTempMode: true } },
    );

    act(() => result.current.markSessionPromoted(sessionId));
    rerender({ routeSessionId: sessionId, isTempMode: false });

    expect(result.current.sessionScopeKey).toBe(createSessionChatBoundaryKey(sessionId));
  });

  it("keeps the composer scope when an urgent update discards the promotion render", async () => {
    const sessionId = buildSessionId("10000000-0000-4000-8000-000000000008");
    const hook = renderDiscardableHook(
      (routeSessionId: SessionId | undefined) => useChatComposerScope(routeSessionId, false),
      noRouteSessionId(),
    );
    act(() => hook.result.current.markSessionPromoted(sessionId));

    await hook.startSuspendedTransition(sessionId);
    await hook.interruptWithUrgentUpdate();
    expect(hook.result.current.sessionScopeKey).toBe(CHAT_BOUNDARY_KEYS.new);
    await hook.finishTransition();

    expect(hook.result.current.sessionScopeKey).toBe(CHAT_BOUNDARY_KEYS.new);
  });
});
