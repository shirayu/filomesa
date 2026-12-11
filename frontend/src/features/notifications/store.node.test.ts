import { describe, expect, it } from "vitest";
import type { NotificationEvent, UserMessageNotificationInput } from "@/types/notifications";
import { createInitialState, NOTIFICATION_HISTORY_LIMIT, notificationReducer } from "./store";

type UserMessageEventOverrides = Partial<UserMessageNotificationInput & Pick<NotificationEvent, "id" | "createdAt">>;

const makeEvent = (overrides: UserMessageEventOverrides = {}): NotificationEvent => ({
  id: overrides.id ?? "id-1",
  kind: "user-message",
  level: "error",
  source: "api",
  message: "something failed",
  createdAt: 0,
  ...overrides,
});

describe("notificationReducer", () => {
  it("adds a history item when a notification is recorded", () => {
    const state = notificationReducer(createInitialState(), { type: "record", event: makeEvent() });

    expect(state.history).toHaveLength(1);
    expect(state.history[0]).toMatchObject({ id: "id-1", message: "something failed", read: false });
  });

  it("does not add a history item when historyPolicy is discard", () => {
    const state = notificationReducer(createInitialState(), {
      type: "record",
      event: makeEvent({ historyPolicy: "discard" }),
    });

    expect(state.history).toHaveLength(0);
  });

  it("updates the existing item and moves it to the front of history when dedupeKey matches", () => {
    // NotificationProvider.notify() resolves event.id to event.dedupeKey before dispatching,
    // so the reducer matches dedupeKey against the stored item's id.
    let state = notificationReducer(createInitialState(), {
      type: "record",
      event: makeEvent({ id: "dedupe-a", dedupeKey: "dedupe-a", message: "first" }),
    });
    state = notificationReducer(state, {
      type: "record",
      event: makeEvent({ id: "id-other", message: "other" }),
    });

    expect(state.history.map((item) => item.message)).toEqual(["other", "first"]);

    state = notificationReducer(state, {
      type: "record",
      event: makeEvent({ id: "dedupe-a", dedupeKey: "dedupe-a", message: "second" }),
    });

    expect(state.history).toHaveLength(2);
    expect(state.history[0]).toMatchObject({ id: "dedupe-a", message: "second" });
    expect(state.history[1]).toMatchObject({ id: "id-other", message: "other" });
  });

  it("evicts the oldest item once the history exceeds the limit", () => {
    let state = createInitialState();
    for (let i = 0; i < NOTIFICATION_HISTORY_LIMIT + 1; i++) {
      state = notificationReducer(state, { type: "record", event: makeEvent({ id: `id-${i}` }) });
    }

    expect(state.history).toHaveLength(NOTIFICATION_HISTORY_LIMIT);
    expect(state.history.some((item) => item.id === "id-0")).toBe(false);
    expect(state.history[0]?.id).toBe(`id-${NOTIFICATION_HISTORY_LIMIT}`);
  });

  it("removes only the targeted item on dismiss", () => {
    let state = notificationReducer(createInitialState(), { type: "record", event: makeEvent({ id: "id-1" }) });
    state = notificationReducer(state, { type: "record", event: makeEvent({ id: "id-2" }) });

    state = notificationReducer(state, { type: "dismiss", id: "id-1" });

    expect(state.history.map((item) => item.id)).toEqual(["id-2"]);
  });

  it("clears all history items on clearAll", () => {
    let state = notificationReducer(createInitialState(), { type: "record", event: makeEvent({ id: "id-1" }) });
    state = notificationReducer(state, { type: "record", event: makeEvent({ id: "id-2" }) });

    state = notificationReducer(state, { type: "clearAll" });

    expect(state.history).toEqual([]);
  });

  it("clears only read items on clearRead", () => {
    let state = notificationReducer(createInitialState(), { type: "record", event: makeEvent({ id: "id-1" }) });
    state = notificationReducer(state, { type: "record", event: makeEvent({ id: "id-2" }) });
    state = notificationReducer(state, { type: "markRead", id: "id-1" });

    state = notificationReducer(state, { type: "clearRead" });

    expect(state.history.map((item) => item.id)).toEqual(["id-2"]);
  });

  it("clears only items from the targeted source on clearBySource", () => {
    let state = notificationReducer(createInitialState(), {
      type: "record",
      event: makeEvent({ id: "id-1", source: "api" }),
    });
    state = notificationReducer(state, {
      type: "record",
      event: makeEvent({ id: "id-2", source: "workflow" }),
    });

    state = notificationReducer(state, { type: "clearBySource", source: "api" });

    expect(state.history.map((item) => item.id)).toEqual(["id-2"]);
  });

  it("only flips the read flag for the targeted item on markRead", () => {
    let state = notificationReducer(createInitialState(), { type: "record", event: makeEvent({ id: "id-1" }) });
    state = notificationReducer(state, { type: "record", event: makeEvent({ id: "id-2" }) });

    state = notificationReducer(state, { type: "markRead", id: "id-1" });

    expect(state.history.find((item) => item.id === "id-1")?.read).toBe(true);
    expect(state.history.find((item) => item.id === "id-2")?.read).toBe(false);
  });
});
