import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { STORAGE_KEYS } from "@/constants/cache";
import {
  clearStorage,
  clearUserScopedStorage,
  getSessionStorageValue,
  getStorageValue,
  hasSessionStorageKey,
  hasStorageKey,
  removeLegacyWorkflowPinnedPreference,
  removeSessionStorageValue,
  removeStorageValue,
  setSessionStorageValue,
  setStorageValue,
} from "./storage";

const KEY = STORAGE_KEYS.SIDEBAR_COLLAPSED;

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});

afterEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("session storage", () => {
  it("supports typed JSON round-trip in the session area", () => {
    const value = { text: "draft" };
    expect(setSessionStorageValue({ key: STORAGE_KEYS.COMPOSER_TEXT_DRAFT }, value)).toBe(true);
    expect(getSessionStorageValue({ key: STORAGE_KEYS.COMPOSER_TEXT_DRAFT })).toEqual(value);
    expect(hasSessionStorageKey(STORAGE_KEYS.COMPOSER_TEXT_DRAFT)).toBe(true);

    removeSessionStorageValue(STORAGE_KEYS.COMPOSER_TEXT_DRAFT);
    expect(hasSessionStorageKey(STORAGE_KEYS.COMPOSER_TEXT_DRAFT)).toBe(false);
  });

  it("returns the default when session storage contains invalid JSON", () => {
    sessionStorage.setItem(STORAGE_KEYS.COMPOSER_TEXT_DRAFT, "{invalid");
    vi.spyOn(console, "error").mockImplementation(() => {});

    expect(getSessionStorageValue({ key: STORAGE_KEYS.COMPOSER_TEXT_DRAFT, defaultValue: null })).toBeNull();
  });
});

describe("getStorageValue", () => {
  it("returns stored JSON value", () => {
    localStorage.setItem(KEY, JSON.stringify(true));
    expect(getStorageValue({ key: KEY })).toBe(true);
  });

  it("returns defaultValue when key is absent", () => {
    expect(getStorageValue({ key: KEY, defaultValue: false })).toBe(false);
  });

  it("returns null when key is absent and no default", () => {
    expect(getStorageValue({ key: KEY })).toBeNull();
  });

  it("uses custom deserializer", () => {
    localStorage.setItem(KEY, "hello");
    const result = getStorageValue({ key: KEY, deserializer: (v) => v.toUpperCase() });
    expect(result).toBe("HELLO");
  });

  it("returns defaultValue on JSON parse error", () => {
    localStorage.setItem(KEY, "{invalid json");
    const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(getStorageValue({ key: KEY, defaultValue: "fallback" })).toBe("fallback");
    expect(consoleSpy).toHaveBeenCalled();
  });

  it("returns null on JSON parse error with no default", () => {
    localStorage.setItem(KEY, "{invalid");
    vi.spyOn(console, "error").mockImplementation(() => {});
    expect(getStorageValue({ key: KEY })).toBeNull();
  });
});

describe("setStorageValue", () => {
  it("stores a value and returns true", () => {
    const result = setStorageValue({ key: KEY }, 42);
    expect(result).toBe(true);
    expect(localStorage.getItem(KEY)).toBe("42");
  });

  it("uses custom serializer", () => {
    const result = setStorageValue({ key: KEY, serializer: (v: string) => v.toUpperCase() }, "hello");
    expect(result).toBe(true);
    expect(localStorage.getItem(KEY)).toBe("HELLO");
  });

  it("returns false and logs error when serializer throws", () => {
    const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    const result = setStorageValue(
      {
        key: KEY,
        serializer: () => {
          throw new Error("serialize error");
        },
      },
      "value",
    );
    expect(result).toBe(false);
    expect(consoleSpy).toHaveBeenCalled();
  });
});

describe("removeStorageValue", () => {
  it("removes an existing key", () => {
    localStorage.setItem(KEY, "value");
    removeStorageValue(KEY);
    expect(localStorage.getItem(KEY)).toBeNull();
  });

  it("does not throw when key does not exist", () => {
    expect(() => removeStorageValue(KEY)).not.toThrow();
  });

  it("removes the retired workflow pin preference", () => {
    localStorage.setItem("workflow_pinned", "[]");
    removeLegacyWorkflowPinnedPreference();
    expect(localStorage.getItem("workflow_pinned")).toBeNull();
  });
});

describe("clearStorage", () => {
  it("removes all keys", () => {
    localStorage.setItem(KEY, "1");
    localStorage.setItem(STORAGE_KEYS.WORKFLOW_PANEL_OPEN, "2");
    clearStorage();
    expect(localStorage.length).toBe(0);
  });

  it("is safe to call on an empty storage", () => {
    expect(() => clearStorage()).not.toThrow();
  });
});

describe("clearUserScopedStorage", () => {
  it("keeps application and device scoped keys", () => {
    localStorage.setItem(STORAGE_KEYS.SIDEBAR_COLLAPSED, "application");
    localStorage.setItem(STORAGE_KEYS.WORKFLOW_PANEL_OPEN, "device");

    clearUserScopedStorage();

    expect(localStorage.getItem(STORAGE_KEYS.SIDEBAR_COLLAPSED)).toBe("application");
    expect(localStorage.getItem(STORAGE_KEYS.WORKFLOW_PANEL_OPEN)).toBe("device");
  });

  it("clears user-scoped session keys on logout", () => {
    sessionStorage.setItem(STORAGE_KEYS.COMPOSER_TEXT_DRAFT, "draft");

    clearUserScopedStorage();

    expect(sessionStorage.getItem(STORAGE_KEYS.COMPOSER_TEXT_DRAFT)).toBeNull();
  });
});

describe("hasStorageKey", () => {
  it("returns true when key exists", () => {
    localStorage.setItem(KEY, "value");
    expect(hasStorageKey(KEY)).toBe(true);
  });

  it("returns false when key is absent", () => {
    expect(hasStorageKey(KEY)).toBe(false);
  });
});
