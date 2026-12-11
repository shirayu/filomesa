import { waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { events, getSetupStatus } = vi.hoisted(() => {
  const events: string[] = [];
  return { events, getSetupStatus: vi.fn() };
});

vi.mock("@/types/setup-api/sdk.gen", () => ({
  getSetupStatusSetupStatusGet: getSetupStatus,
  postSetupCompleteSetupCompletePost: vi.fn(),
}));

describe("setup entry", () => {
  beforeEach(() => {
    document.body.innerHTML = '<div id="root"></div>';
    events.length = 0;
    getSetupStatus.mockImplementation(() => {
      events.push("first-setup-request");
      return Promise.resolve({ data: { installation_status: "PENDING" }, error: undefined });
    });
    window.localStorage.clear();
    window.sessionStorage.clear();
    window.history.replaceState(null, "", "/#code=7.claim-secret");
    const originalReplaceState = window.history.replaceState.bind(window.history);
    vi.spyOn(window.history, "replaceState").mockImplementation((state, title, url) => {
      events.push("replaceState");
      originalReplaceState(state, title, url);
    });
  });

  it("consumes the claim before the first setup request and mounts only the setup app", async () => {
    await import("./setup-main");

    await waitFor(() => expect(getSetupStatus).toHaveBeenCalled());
    expect(events.slice(0, 2)).toEqual(["replaceState", "first-setup-request"]);
    expect(window.location.hash).toBe("");
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
    expect(document.body.textContent).toContain("Set up FiloMesa");
  });
});
