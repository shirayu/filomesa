import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { useNavigationActive } from "./useNavigationActive";

const createWrapper = (initialPath: string) => {
  return ({ children }: { children: ReactNode }) => (
    <MemoryRouter initialEntries={[initialPath]}>{children}</MemoryRouter>
  );
};

describe("useNavigationActive", () => {
  it("matches paths with normalized query params", () => {
    const { result } = renderHook(() => useNavigationActive(), {
      wrapper: createWrapper("/chat?b=2&a=1"),
    });

    expect(result.current.isActive("/chat?a=1&b=2")).toBe(true);
    expect(result.current.isActive("/chat?a=2&b=1")).toBe(false);
  });

  it.each([
    ["/chat?model=m1", "/chat", true],
    ["/chat?model=m1&temp=true", "/chat?temp=true", true],
    ["/chat?model=m1&temp=true", "/chat", false],
    ["/chat?workflow=w1", "/chat", true],
    ["/chat?messageId=m1", "/chat", true],
  ])("ignores chat state query params for %s versus %s", (currentPath, href, expected) => {
    const { result } = renderHook(() => useNavigationActive(), {
      wrapper: createWrapper(currentPath),
    });

    expect(result.current.isActive(href)).toBe(expected);
  });

  it("keeps non-chat query params in the active-link comparison", () => {
    const { result } = renderHook(() => useNavigationActive(), {
      wrapper: createWrapper("/chat?filter=active&model=m1"),
    });

    expect(result.current.isActive("/chat?filter=active")).toBe(true);
    expect(result.current.isActive("/chat?filter=archived")).toBe(false);
  });

  it("returns false for different paths", () => {
    const { result } = renderHook(() => useNavigationActive(), {
      wrapper: createWrapper("/chat"),
    });

    expect(result.current.isActive("/other")).toBe(false);
  });

  it("matches models child routes to the models navigation item", () => {
    const { result } = renderHook(() => useNavigationActive(), {
      wrapper: createWrapper("/models/labels"),
    });

    expect(result.current.isActive("/models")).toBe(true);
  });

  it.each([
    ["/chat/session-1?model=m1&workflow=w1", "/chat/session-1"],
    ["/settings/display", "/settings"],
    ["/admin/media/active", "/admin"],
  ])("matches the sidebar root link on nested route %s", (currentPath, href) => {
    const { result } = renderHook(() => useNavigationActive(), {
      wrapper: createWrapper(currentPath),
    });

    expect(result.current.isActive(href)).toBe(true);
  });

  it("does not mark links to other chat fragments as active", () => {
    const { result } = renderHook(() => useNavigationActive(), {
      wrapper: createWrapper("/chat?model=m1#workflows"),
    });

    expect(result.current.isActive("/chat?model=m1#workflows")).toBe(true);
    expect(result.current.isActive("/chat?model=m1#execution")).toBe(false);
    expect(result.current.isActive("/chat?model=m1")).toBe(false);
  });

  it("ignores the current fragment only when the caller opts in", () => {
    const { result } = renderHook(() => useNavigationActive(), {
      wrapper: createWrapper("/chat/s1?model=m1#outline"),
    });

    expect(result.current.isActive("/chat/s1")).toBe(false);
    expect(result.current.isActive("/chat/s1", { ignoreFragment: true })).toBe(true);
    expect(result.current.isActive("/chat/s2", { ignoreFragment: true })).toBe(false);
  });

  it("keeps query matching strict on a settings root route", () => {
    const { result } = renderHook(() => useNavigationActive(), {
      wrapper: createWrapper("/settings?tab=display"),
    });

    expect(result.current.isActive("/settings?tab=display")).toBe(true);
    expect(result.current.isActive("/settings?tab=chat")).toBe(false);
  });
});
