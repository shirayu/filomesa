import { act, render, renderHook, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import React from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { TempChatResetProvider } from "@/hooks/useTempChatReset";
import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import {
  parseChatNotificationScopeId,
  parseErrorId,
  parseRequestCorrelationId,
  parseSessionId,
} from "@/types/semantic-types.gen";
import { ChatNotificationScopeLifecycle, useChatNotificationScope } from "./chatNotificationScope";
import { NotificationProvider, useNotificationActions, useNotificationHistory } from "./NotificationProvider";
import type { SonnerAdapter } from "./sonnerAdapter";

const tempScope = parseChatNotificationScopeId("11111111-1111-4111-8111-111111111111");
const otherTempScope = parseChatNotificationScopeId("22222222-2222-4222-8222-222222222222");
const sessionScope = parseSessionId("33333333-3333-4333-8333-333333333333");

const createAdapter = (): SonnerAdapter => ({
  show: vi.fn(),
  dismissByScope: vi.fn(),
  migrateScope: vi.fn(),
});

const useCombined = () => ({ actions: useNotificationActions(), history: useNotificationHistory() });

describe("NotificationProvider notification scopes", () => {
  beforeEach(() => vi.clearAllMocks());

  const wrapperFor =
    (adapter: SonnerAdapter) =>
    ({ children }: { children: ReactNode }) => (
      <NotificationProvider adapter={adapter}>{children}</NotificationProvider>
    );

  it("clears only the deactivated temporary scope", () => {
    const adapter = createAdapter();
    const { result } = renderHook(useCombined, { wrapper: wrapperFor(adapter) });

    act(() => {
      result.current.actions.activateScope(tempScope, "temporary");
      result.current.actions.activateScope(otherTempScope, "temporary");
      result.current.actions.activateScope(sessionScope, "session");
      result.current.actions.notify({
        kind: "user-message",
        level: "error",
        source: "chat",
        message: "temp",
        scope: tempScope,
      });
      result.current.actions.notify({
        kind: "user-message",
        level: "error",
        source: "chat",
        message: "other",
        scope: otherTempScope,
      });
      result.current.actions.notify({
        kind: "user-message",
        level: "error",
        source: "chat",
        message: "saved",
        scope: sessionScope,
      });
      result.current.actions.notify({ kind: "user-message", level: "error", source: "system", message: "global" });
      result.current.actions.deactivateScope(tempScope);
    });

    expect(result.current.history.map((item) => item.message)).toEqual(["global", "saved", "other"]);
    expect(adapter.dismissByScope).toHaveBeenCalledWith(tempScope);
  });

  it("rejects delayed notifications after temporary scope deactivation", () => {
    const adapter = createAdapter();
    const { result } = renderHook(useCombined, { wrapper: wrapperFor(adapter) });

    act(() => {
      result.current.actions.activateScope(tempScope, "temporary");
      result.current.actions.deactivateScope(tempScope);
      result.current.actions.notify({
        kind: "user-message",
        level: "error",
        source: "chat",
        message: "late",
        scope: tempScope,
      });
    });

    expect(result.current.history).toEqual([]);
    expect(adapter.show).not.toHaveBeenCalled();
  });

  it("retries toast cleanup after a partial adapter failure", () => {
    const dismissByScope = vi
      .fn()
      .mockImplementationOnce(() => {
        throw new Error("toast adapter unavailable");
      })
      .mockImplementationOnce(() => undefined);
    const adapter: SonnerAdapter = { show: vi.fn(), dismissByScope };
    const { result } = renderHook(useCombined, { wrapper: wrapperFor(adapter) });

    act(() => {
      result.current.actions.activateScope(tempScope, "temporary");
      result.current.actions.notify({
        kind: "user-message",
        level: "error",
        source: "chat",
        message: "temporary",
        scope: tempScope,
      });
    });

    let firstCleanupResult = true;
    act(() => {
      firstCleanupResult = result.current.actions.deactivateScope(tempScope);
    });
    expect(firstCleanupResult).toBe(false);
    expect(result.current.history).toEqual([]);
    expect(dismissByScope).toHaveBeenCalledTimes(1);

    let retryCleanupResult = false;
    act(() => {
      retryCleanupResult = result.current.actions.deactivateScope(tempScope);
    });
    expect(retryCleanupResult).toBe(true);
    expect(dismissByScope).toHaveBeenCalledTimes(2);

    act(() => {
      result.current.actions.notify({
        kind: "user-message",
        level: "error",
        source: "chat",
        message: "late",
        scope: tempScope,
      });
    });
    expect(result.current.history).toEqual([]);
  });

  it("promotes history and delayed producers to the saved session scope", () => {
    const adapter = createAdapter();
    const { result } = renderHook(useCombined, { wrapper: wrapperFor(adapter) });

    act(() => {
      result.current.actions.activateScope(tempScope, "temporary");
      result.current.actions.notify({
        kind: "user-message",
        level: "error",
        source: "chat",
        message: "before save",
        scope: tempScope,
      });
      expect(result.current.actions.promoteScope(tempScope, sessionScope)).toBe(true);
      result.current.actions.notify({
        kind: "user-message",
        level: "error",
        source: "chat",
        message: "after save",
        scope: tempScope,
      });
      result.current.actions.deactivateScope(tempScope);
    });

    expect(result.current.history.map((item) => item.message)).toEqual(["after save", "before save"]);
    expect(result.current.history.every((item) => item.scope === sessionScope)).toBe(true);
    expect(adapter.migrateScope).toHaveBeenCalledWith(tempScope, sessionScope);
    expect(adapter.dismissByScope).not.toHaveBeenCalled();
  });

  it("retains backend occurrence and trace fields without inventing an error id", () => {
    const adapter = createAdapter();
    const { result } = renderHook(useCombined, { wrapper: wrapperFor(adapter) });
    const errorId = parseErrorId("44444444-4444-4444-8444-444444444444");
    const requestId = parseRequestCorrelationId("55555555-5555-4555-8555-555555555555");

    act(() => {
      result.current.actions.reportOperationFailure(
        {
          source: "api",
          code: CHAT_ERROR_CODE.GENERAL,
          message: "Server error",
          retryable: false,
          errorId,
          requestCorrelationId: requestId,
          debug: { operation: "chat.send", stream_phase: "terminal" },
        },
        { source: "chat", operationMessage: "Could not send message.", scope: tempScope },
      );
    });

    expect(result.current.history[0]?.error).toMatchObject({
      errorId,
      requestCorrelationId: requestId,
      debug: { operation: "chat.send", stream_phase: "terminal" },
    });
    expect(result.current.history[0]?.error?.actionId).toBeUndefined();
  });

  it("keeps a temporary scope active through StrictMode effect replay", async () => {
    const adapter = createAdapter();
    // biome-ignore lint/correctness/noComponentHookFactories: This component is scoped to one test fixture.
    const ScopeProbe = () => {
      const { notify } = useNotificationActions();
      const history = useNotificationHistory();
      const scope = useChatNotificationScope();
      return (
        <>
          <button
            type="button"
            onClick={() =>
              notify({
                kind: "user-message",
                level: "error",
                source: "chat",
                message: "strict-mode notification",
                scope,
              })
            }
          >
            notify
          </button>
          <output>{history.map((item) => item.message).join(",")}</output>
        </>
      );
    };

    render(
      <React.StrictMode>
        <NotificationProvider adapter={adapter}>
          <TempChatResetProvider>
            <MemoryRouter initialEntries={["/chat?temp=true"]}>
              <ChatNotificationScopeLifecycle>
                <ScopeProbe />
              </ChatNotificationScopeLifecycle>
            </MemoryRouter>
          </TempChatResetProvider>
        </NotificationProvider>
      </React.StrictMode>,
    );

    await act(async () => {
      await Promise.resolve();
    });
    act(() => screen.getByRole("button", { name: "notify" }).click());

    expect(screen.getByRole("status")).toHaveTextContent("strict-mode notification");
    expect(adapter.show).toHaveBeenCalled();
  });
});
