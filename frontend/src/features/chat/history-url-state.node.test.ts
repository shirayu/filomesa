import { describe, expect, it } from "vitest";
import {
  DEFAULT_CHAT_HISTORY_URL_STATE,
  parseChatHistoryUrlState,
  serializeChatHistoryUrlState,
} from "./history-url-state";

describe("chat history URL state", () => {
  it("parses the user-facing page number and sort", () => {
    const state = parseChatHistoryUrlState(
      new URLSearchParams("page=3&title=project%20orion&model=openai%2Fgpt-4&sort=title_asc"),
    );

    expect(state).toEqual({
      page: 2,
      pageSize: 10,
      sort: "title_asc",
    });
  });

  it("normalizes malformed URL values to safe defaults", () => {
    expect(parseChatHistoryUrlState(new URLSearchParams("page=0&model=&sort=unknown"))).toEqual(
      DEFAULT_CHAT_HISTORY_URL_STATE,
    );
  });

  it("serializes API page indexes and sort while removing removed filters", () => {
    const params = serializeChatHistoryUrlState(
      {
        page: 1,
        pageSize: 20,
        sort: "title_asc",
      },
      new URLSearchParams("title=project&model=openai%2Fgpt-4"),
    );

    expect(params.toString()).toBe("page=2&limit=20&sort=title_asc");
  });

  it("normalizes unsupported page sizes", () => {
    expect(parseChatHistoryUrlState(new URLSearchParams("limit=15")).pageSize).toBe(10);
    expect(parseChatHistoryUrlState(new URLSearchParams("limit=50")).pageSize).toBe(50);
  });

  it("omits default values while preserving unrelated query parameters", () => {
    const params = serializeChatHistoryUrlState(DEFAULT_CHAT_HISTORY_URL_STATE, new URLSearchParams("tab=history"));

    expect(params.toString()).toBe("tab=history");
  });
});
