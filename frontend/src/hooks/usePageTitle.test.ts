import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { usePageTitle } from "./usePageTitle";

describe("usePageTitle", () => {
  let originalTitle: string;

  beforeEach(() => {
    originalTitle = document.title;
  });

  afterEach(() => {
    document.title = originalTitle;
  });

  it("should set the document title", () => {
    renderHook(() => usePageTitle("Test Page"));
    expect(document.title).toBe("Test Page");
  });

  it("should keep the title on unmount to avoid a flash during page transitions", () => {
    const { unmount } = renderHook(() => usePageTitle("Test Page"));
    expect(document.title).toBe("Test Page");

    unmount();
    expect(document.title).toBe("Test Page");
  });

  it("should not change title if empty string is provided", () => {
    document.title = "Previous Title";
    renderHook(() => usePageTitle(""));
    expect(document.title).toBe("Previous Title");
  });

  it("should update the document title through multiple chat session changes", () => {
    const { rerender } = renderHook(({ title }) => usePageTitle(title), {
      initialProps: { title: "New Chat" },
    });

    expect(document.title).toBe("New Chat");

    rerender({ title: "My Chat Session" });
    expect(document.title).toBe("My Chat Session");

    rerender({ title: "Updated Session Title" });
    expect(document.title).toBe("Updated Session Title");
  });

  it("should handle special characters in title", () => {
    renderHook(() => usePageTitle("Chat: Test & <Special> 'Characters'"));
    expect(document.title).toBe("Chat: Test & <Special> 'Characters'");
  });
});
