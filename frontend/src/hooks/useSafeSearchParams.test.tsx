import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const routerState = vi.hoisted(() => ({
  pathname: "/chat",
  setSearchParams: vi.fn(),
}));

vi.mock("react-router", () => ({
  useLocation: () => ({ pathname: routerState.pathname }),
  useSearchParams: () => [new URLSearchParams("model=e2e-gw3%2Fmock"), routerState.setSearchParams],
}));

import { useSafeSearchParams } from "./useSafeSearchParams";

describe("useSafeSearchParams", () => {
  afterEach(() => {
    routerState.pathname = "/chat";
    routerState.setSearchParams.mockClear();
    window.history.replaceState({}, "", "/chat");
  });

  it("ignores a search update after navigation leaves the owning route", () => {
    window.history.replaceState({}, "", "/chat");
    const { result } = renderHook(() => useSafeSearchParams());
    window.history.replaceState({}, "", "/settings");

    result.current[1](new URLSearchParams("model=stale"));

    expect(routerState.setSearchParams).not.toHaveBeenCalled();
  });

  it("applies a search update while the browser remains on the owning route", () => {
    const { result } = renderHook(() => useSafeSearchParams());
    const nextParams = new URLSearchParams("model=current");

    result.current[1](nextParams);

    expect(routerState.setSearchParams).toHaveBeenCalledWith(nextParams, undefined);
  });
});
