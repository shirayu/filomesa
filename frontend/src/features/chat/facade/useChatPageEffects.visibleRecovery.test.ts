import { act, renderHook } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ChatHistoryResponse } from "@/features/chat/sessions/chatHistoryQueryTypes";
import { consumePendingReconciliationTrigger } from "@/features/chat/sessions/chatHistoryReconciliationTrigger";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { buildSessionId, buildSessionRevision, buildSettlementGeneration } from "@/test/utils/semantic-type-builders";
import type { ChatBoundaryKey, SessionId } from "@/types/semantic-types.gen";
import { useChatPageEffects } from "./useChatPageEffects";
import {
  buildChatHistoryResponse,
  buildMessage,
  buildSessionResponse,
  createParams,
  createTestQueryClient,
  type EffectParams,
  setupDomEffectTestEnv,
  teardownDomEffectTestEnv,
} from "./useChatPageEffects.testUtils";

const sessionId: SessionId = buildSessionId("session-1");

const buildHistory = (revision: number, assistantId: string, content: string): ChatHistoryResponse =>
  buildChatHistoryResponse(
    buildSessionResponse(sessionId, { revision: buildSessionRevision(revision) }),
    [buildMessage("root", null, "user", "question"), buildMessage(assistantId, "root", "assistant", content)],
    { settlement_generation: buildSettlementGeneration(revision) },
  );

describe("useChatPageEffects - visible history recovery", () => {
  let visibilityState: DocumentVisibilityState;

  beforeEach(() => {
    setupDomEffectTestEnv();
    visibilityState = "visible";
    vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibilityState);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    teardownDomEffectTestEnv();
  });

  const advanceLifecycleFrame = async () => {
    await act(async () => {
      vi.advanceTimersByTime(20);
      await Promise.resolve();
    });
  };

  it("reconciles only the active persisted session after hidden-to-visible recovery", async () => {
    const params = createParams({
      isLoading: false,
      sessionId,
      currentSessionId: sessionId,
      queryClient: createTestQueryClient(),
    });
    const { unmount } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    visibilityState = "hidden";
    act(() => document.dispatchEvent(new Event("visibilitychange")));
    await advanceLifecycleFrame();
    expect(params.queryClient.refetchQueries).not.toHaveBeenCalled();

    visibilityState = "visible";
    act(() => document.dispatchEvent(new Event("visibilitychange")));
    await advanceLifecycleFrame();

    expect(params.queryClient.refetchQueries).toHaveBeenCalledOnce();
    expect(params.queryClient.refetchQueries).toHaveBeenCalledWith(
      {
        queryKey: ["chat", "history", sessionId],
      },
      { throwOnError: true },
    );
    expect(consumePendingReconciliationTrigger(sessionId)).toEqual({
      reason: "visible",
      onPersistedActionOutcome: undefined,
    });
    expect(params.queryClient.invalidateQueries).not.toHaveBeenCalled();

    unmount();
    act(() => {
      window.dispatchEvent(new Event("focus"));
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await advanceLifecycleFrame();
    expect(params.queryClient.refetchQueries).toHaveBeenCalledOnce();
  });

  it("reconciles on window focus while the document remains visible", async () => {
    const params = createParams({
      isLoading: false,
      sessionId,
      currentSessionId: sessionId,
      queryClient: createTestQueryClient(),
    });
    renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    act(() => window.dispatchEvent(new Event("focus")));
    await advanceLifecycleFrame();

    expect(params.queryClient.refetchQueries).toHaveBeenCalledWith(
      {
        queryKey: ["chat", "history", sessionId],
      },
      { throwOnError: true },
    );
    expect(consumePendingReconciliationTrigger(sessionId)).toEqual({
      reason: "visible",
      onPersistedActionOutcome: undefined,
    });
  });

  it("coalesces visibility and focus bursts with later triggers during the same in-flight recovery", async () => {
    let resolveRecovery: () => void = () => undefined;
    const recovery = new Promise<void>((resolve) => {
      resolveRecovery = resolve;
    });
    const params = createParams({
      isLoading: false,
      sessionId,
      currentSessionId: sessionId,
      queryClient: createTestQueryClient(),
    });
    params.queryClient.refetchQueries = vi.fn().mockReturnValue(recovery);
    renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    visibilityState = "hidden";
    act(() => document.dispatchEvent(new Event("visibilitychange")));
    visibilityState = "visible";
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
      window.dispatchEvent(new Event("focus"));
    });
    await advanceLifecycleFrame();
    expect(params.queryClient.refetchQueries).toHaveBeenCalledOnce();

    act(() => window.dispatchEvent(new Event("focus")));
    await advanceLifecycleFrame();
    expect(params.queryClient.refetchQueries).toHaveBeenCalledOnce();

    await act(async () => {
      resolveRecovery();
      await recovery;
    });
    act(() => window.dispatchEvent(new Event("focus")));
    await advanceLifecycleFrame();
    expect(params.queryClient.refetchQueries).toHaveBeenCalledTimes(2);
  });

  it.each([
    {
      name: "a temporary chat",
      overrides: { isTempMode: true, sessionId: undefined, currentSessionId: undefined },
    },
    {
      name: "a route without an active session",
      overrides: { isTempMode: false, sessionId: undefined, currentSessionId: undefined },
    },
    {
      name: "a route whose session is not the active chat state",
      overrides: { isTempMode: false, sessionId, currentSessionId: buildSessionId("session-2") },
    },
  ])("does not reconcile $name", async ({ overrides }) => {
    const params = createParams({ isLoading: false, queryClient: createTestQueryClient(), ...overrides });
    renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    act(() => window.dispatchEvent(new Event("focus")));
    await advanceLifecycleFrame();

    expect(params.queryClient.refetchQueries).not.toHaveBeenCalled();
  });

  it("keeps overflow's partial buffer until delayed recovery applies the canonical saved answer", async () => {
    const initialHistory = buildHistory(1, "assistant-local", "partial answer before delivery overflow");
    const recoveredHistory = buildHistory(2, "assistant-canonical", "canonical terminal answer");
    let resolveRecovery: () => void = () => undefined;
    const recovery = new Promise<void>((resolve) => {
      resolveRecovery = resolve;
    });
    let updateHistory: (history: ChatHistoryResponse) => void = () => undefined;
    const params = createParams({
      isLoading: true,
      sessionId,
      currentSessionId: sessionId,
      historyData: initialHistory,
      queryClient: createTestQueryClient(),
    });
    params.queryClient.refetchQueries = vi.fn().mockImplementation(async () => {
      await recovery;
      updateHistory(recoveredHistory);
    });

    const { rerender } = renderHook(
      ({ isLoading }: { isLoading: boolean }) => {
        const [historyData, setHistoryData] = useState(initialHistory);
        updateHistory = setHistoryData;
        useChatPageEffects({ ...params, isLoading, historyData });
      },
      { initialProps: { isLoading: true } },
    );
    await advanceLifecycleFrame();
    vi.mocked(params.loadChatHistory).mockClear();

    act(() => window.dispatchEvent(new Event("focus")));
    await advanceLifecycleFrame();
    expect(params.queryClient.refetchQueries).toHaveBeenCalledOnce();
    expect(params.loadChatHistory).not.toHaveBeenCalled();

    await act(async () => {
      resolveRecovery();
      await recovery;
    });
    rerender({ isLoading: false });
    await advanceLifecycleFrame();
    expect(params.loadChatHistory).toHaveBeenCalledWith(recoveredHistory.runtime_history.messages, null);
    expect(recoveredHistory.runtime_history.messages.at(-1)?.parts).toEqual([
      { type: "text", text: "canonical terminal answer" },
    ]);
  });

  it("preserves dirty local state until a later safe canonical response can be applied", async () => {
    const initialHistory = buildHistory(1, "assistant-local", "dirty local answer");
    const recoveredHistory = buildHistory(2, "assistant-canonical", "canonical answer");
    let updateHistory: (history: ChatHistoryResponse) => void = () => undefined;
    const dirtySaveBoundaryKeyRef: { current: ChatBoundaryKey | null } = {
      current: createSessionChatBoundaryKey(sessionId),
    };
    const params = createParams({
      isLoading: false,
      sessionId,
      currentSessionId: sessionId,
      historyData: initialHistory,
      dirtySaveBoundaryKeyRef,
      queryClient: createTestQueryClient(),
    });
    params.queryClient.refetchQueries = vi.fn().mockImplementation(async () => {
      updateHistory(recoveredHistory);
    });

    const { rerender } = renderHook(
      ({ historyVersion }: { historyVersion: number }) => {
        const [historyData, setHistoryData] = useState(initialHistory);
        updateHistory = setHistoryData;
        useChatPageEffects({
          ...params,
          historyData: historyVersion === historyData.runtime_history.revision ? historyData : { ...historyData },
        });
      },
      { initialProps: { historyVersion: 1 } },
    );

    act(() => window.dispatchEvent(new Event("focus")));
    await advanceLifecycleFrame();
    expect(params.loadChatHistory).not.toHaveBeenCalled();

    dirtySaveBoundaryKeyRef.current = null;
    rerender({ historyVersion: 3 });
    await advanceLifecycleFrame();
    expect(params.loadChatHistory).toHaveBeenCalledWith(recoveredHistory.runtime_history.messages, null);
  });
});
