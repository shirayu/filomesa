import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { STORAGE_KEYS } from "@/constants/cache";
import { parseStoredBoolean } from "@/services/storage";
import { useLocalStorage } from "./useLocalStorage";

describe("useLocalStorage", () => {
  beforeEach(() => {
    window.localStorage.removeItem(STORAGE_KEYS.WORKFLOW_PANEL_OPEN);
  });

  it("keeps setter references stable when config object is recreated", () => {
    const { result, rerender } = renderHook(() =>
      useLocalStorage<boolean>({
        key: STORAGE_KEYS.WORKFLOW_PANEL_OPEN,
        defaultValue: true,
        deserializer: parseStoredBoolean,
      }),
    );

    const firstSetter = result.current[1];
    const firstRemover = result.current[2];

    rerender();

    expect(result.current[1]).toBe(firstSetter);
    expect(result.current[2]).toBe(firstRemover);
  });

  it("updates mounted state from native storage events only for notify keys", () => {
    const { result } = renderHook(() =>
      useLocalStorage<"collapsed" | "expanded">({
        key: STORAGE_KEYS.SIDEBAR_COLLAPSED,
        defaultValue: "expanded",
        deserializer: (value) => {
          const parsed: unknown = JSON.parse(value);
          return parsed === true ? "collapsed" : "expanded";
        },
      }),
    );

    act(() => {
      window.dispatchEvent(
        new StorageEvent("storage", {
          key: STORAGE_KEYS.SIDEBAR_COLLAPSED,
          newValue: JSON.stringify(true),
        }),
      );
    });

    expect(result.current[0]).toBe("collapsed");
  });
});
