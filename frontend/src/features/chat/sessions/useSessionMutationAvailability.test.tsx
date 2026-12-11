import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { buildSessionId, buildSessionRevision } from "@/test/utils/semantic-type-builders";
import {
  closeSessionMutationGate,
  commitAcceptedApplyRevision,
  resetChatSaveCoordinatorForTest,
  SESSION_MUTATION_AVAILABILITY,
} from "./chatSaveCoordinator";
import { useSessionMutationAvailability } from "./useSessionMutationAvailability";

describe("useSessionMutationAvailability", () => {
  beforeEach(() => resetChatSaveCoordinatorForTest());

  it("reacts only to the current session gate and reopens after accepted apply", () => {
    const currentSessionId = buildSessionId("current-session");
    const otherSessionId = buildSessionId("other-session");
    const { result } = renderHook(() => useSessionMutationAvailability(currentSessionId));

    expect(result.current).toBe(SESSION_MUTATION_AVAILABILITY.AVAILABLE);

    act(() => closeSessionMutationGate(otherSessionId));
    expect(result.current).toBe(SESSION_MUTATION_AVAILABILITY.AVAILABLE);

    act(() => closeSessionMutationGate(currentSessionId));
    expect(result.current).toBe(SESSION_MUTATION_AVAILABILITY.CANONICAL_UPDATE_REQUIRED);

    act(() => commitAcceptedApplyRevision(currentSessionId, buildSessionRevision(2)));
    expect(result.current).toBe(SESSION_MUTATION_AVAILABILITY.AVAILABLE);
  });

  it("keeps temporary and unsaved chats available", () => {
    const { result } = renderHook(() => useSessionMutationAvailability(undefined));

    act(() => closeSessionMutationGate(buildSessionId("persisted-session")));

    expect(result.current).toBe(SESSION_MUTATION_AVAILABILITY.AVAILABLE);
  });
});
