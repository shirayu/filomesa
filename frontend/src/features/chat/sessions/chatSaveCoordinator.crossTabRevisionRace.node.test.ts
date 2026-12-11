import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatSessionResponse } from "@/types/api/types.gen";
import { parseSessionRevision } from "@/types/semantic-types.gen";
import {
  commitRevisionFromCreateResponse,
  commitRevisionFromMutationResult,
  getExpectedSessionRevision,
  resetChatSaveCoordinatorForTest,
} from "./chatSaveCoordinator";

const sessionId = buildSessionId("cross-tab-revision-race");

const sessionResponse = (revision: number): ChatSessionResponse =>
  ({
    id: sessionId,
    user_id: buildUserId("cross-tab-revision-race-user"),
    title: "Session",
    created_at: "2026-07-14T00:00:00Z",
    last_activity: "2026-07-14T00:00:00Z",
    revision: parseSessionRevision(revision),
  }) satisfies ChatSessionResponse;

describe("cross-tab settlement revision race", () => {
  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
  });

  afterEach(() => {
    resetChatSaveCoordinatorForTest();
  });

  it("keeps the newer revision when a stale response arrives after a newer mutation result", () => {
    // This tab's own mutation settles at revision 5 first (e.g. because a sibling tab's
    // canonical change already advanced the session before this tab's in-flight response
    // returns). The response that was in flight for the older revision must not regress
    // the shared revision baton.
    commitRevisionFromMutationResult(sessionId, parseSessionRevision(5));
    expect(getExpectedSessionRevision(sessionId)).toBe(5);

    commitRevisionFromCreateResponse(sessionResponse(3));

    expect(getExpectedSessionRevision(sessionId)).toBe(5);
  });

  it("adopts a newer response revision over an older mutation result regardless of arrival order", () => {
    // Reversing the arrival order of the same two revisions must still converge on the
    // newer one: the guard compares revisions, not arrival order.
    commitRevisionFromCreateResponse(sessionResponse(3));
    expect(getExpectedSessionRevision(sessionId)).toBe(3);

    commitRevisionFromMutationResult(sessionId, parseSessionRevision(5));

    expect(getExpectedSessionRevision(sessionId)).toBe(5);
  });
});
