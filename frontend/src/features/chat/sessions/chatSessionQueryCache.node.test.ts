import { describe, expect, it } from "vitest";
import {
  applySessionUpdate,
  chatSessionQueryKeys,
  restoreSessionQueries,
  snapshotSessionQueries,
} from "./chatSessionQueryCache";
import { createListResponse, createTestQueryClient, createTestSession } from "./useChatSessionQueries.test-helpers";

describe("chat session query cache", () => {
  it("keeps paged and infinite query keys distinct while sharing the session prefix", () => {
    const infiniteKey = chatSessionQueryKeys.infinite({ limit: 10 });
    const pageZeroKey = chatSessionQueryKeys.paged({ page: 0, limit: 10 });
    const pageOneKey = chatSessionQueryKeys.paged({ page: 1, limit: 10 });

    expect(infiniteKey).not.toEqual(pageZeroKey);
    expect(pageZeroKey).not.toEqual(pageOneKey);
    expect(infiniteKey.slice(0, 2)).toEqual(chatSessionQueryKeys.all);
    expect(pageZeroKey.slice(0, 2)).toEqual(chatSessionQueryKeys.all);
  });

  it("updates paged and infinite session data without changing either shape", () => {
    const queryClient = createTestQueryClient();
    const removedSession = createTestSession({ id: "session-removed" });
    const keptSession = createTestSession({ id: "session-kept" });
    const infiniteKey = chatSessionQueryKeys.infinite({ limit: 10 });
    const pagedKey = chatSessionQueryKeys.paged({ page: 1, limit: 10 });

    queryClient.setQueryData(infiniteKey, {
      pageParams: [0, 1],
      pages: [createListResponse([removedSession, keptSession]), createListResponse([removedSession], { page: 1 })],
    });
    queryClient.setQueryData(pagedKey, createListResponse([removedSession, keptSession], { page: 1 }));

    applySessionUpdate(queryClient, (page) => ({
      ...page,
      sessions: page.sessions.filter((session) => session.id !== removedSession.id),
    }));

    expect(queryClient.getQueryData(infiniteKey)).toEqual({
      pageParams: [0, 1],
      pages: [
        createListResponse([keptSession], { total_count: 2 }),
        createListResponse([], { page: 1, total_count: 1 }),
      ],
    });
    expect(queryClient.getQueryData(pagedKey)).toEqual(createListResponse([keptSession], { page: 1, total_count: 2 }));
    expect(queryClient.getQueryData(pagedKey)).not.toHaveProperty("pages");
  });

  it("restores paged and infinite snapshots after an optimistic update fails", () => {
    const queryClient = createTestQueryClient();
    const session = createTestSession({ id: "session-1", title: "Original" });
    const infiniteKey = chatSessionQueryKeys.infinite({ limit: 10 });
    const pagedKey = chatSessionQueryKeys.paged({ page: 0, limit: 10 });
    const infiniteData = {
      pageParams: [0],
      pages: [createListResponse([session])],
    };
    const pagedData = createListResponse([session]);

    queryClient.setQueryData(infiniteKey, infiniteData);
    queryClient.setQueryData(pagedKey, pagedData);
    const snapshots = snapshotSessionQueries(queryClient);

    applySessionUpdate(queryClient, (page) => ({
      ...page,
      sessions: page.sessions.map((item) => ({ ...item, title: "Optimistic" })),
    }));
    restoreSessionQueries(queryClient, snapshots);

    expect(queryClient.getQueryData(infiniteKey)).toEqual(infiniteData);
    expect(queryClient.getQueryData(pagedKey)).toEqual(pagedData);
  });
});
